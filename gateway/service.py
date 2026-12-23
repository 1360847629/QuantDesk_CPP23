"""Private QuantDesk paper gateway. No configurable broker hostname."""
import contextlib
import fcntl
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import time
from typing import Literal
from uuid import UUID

import httpx
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(os.getenv("QD_STATE", "/state"))
CONFIG = Path(os.getenv("QD_USERS", "/run/secrets/users"))
PAPER = "https://paper-api.alpaca.markets/v2"
DONE = {"filled", "canceled", "expired", "rejected"}
api = FastAPI(title="QuantDesk • private equity paper orders")
logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)


@api.middleware("http")
async def private_response(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    return response


def users():
    cfg = json.loads(CONFIG.read_text())
    tokens, accounts = set(), set()
    for name, u in cfg.items():
        token = u["sha256"]
        if (not re.fullmatch("[a-z][a-z0-9_]{0,31}", name)
                or not re.fullmatch("[a-f0-9]{64}", token) or token in tokens
                or u["role"] not in ("trader", "auditor")):
            raise ValueError("Invalid or duplicate principal")
        tokens.add(token)
        if u["role"] == "trader":
            if not u["key"] or not u["secret"] or u["key"] in accounts:
                raise ValueError("Each trader needs separate paper credentials")
            accounts.add(u["key"])
    return cfg


def principal(auth: HTTPAuthorizationCredentials = Depends(HTTPBearer())):
    digest = hashlib.sha256(auth.credentials.encode()).hexdigest()
    for name, u in users().items():
        if hmac.compare_digest(u["sha256"], digest):
            return name, u
    raise HTTPException(401, "Invalid token")


@contextlib.contextmanager
def transaction():
    db = sqlite3.connect(ROOT/"orders.sqlite", timeout=10)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS orders(
                id TEXT PRIMARY KEY, owner TEXT, account TEXT, ticket TEXT, status TEXT,
                cancel INTEGER DEFAULT 0, filled TEXT DEFAULT '0', average TEXT,
                created REAL, checked REAL DEFAULT 0)""")
            db.execute("CREATE INDEX IF NOT EXISTS by_owner ON orders(owner,created)")
            db.execute("CREATE TABLE IF NOT EXISTS paused(owner TEXT PRIMARY KEY)")
            db.execute("CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY, event TEXT, digest TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS heartbeat(id INTEGER PRIMARY KEY, ts REAL)")
            yield db
    finally:
        db.close()


def chain(prev, event):
    return hashlib.sha256((prev+event).encode()).hexdigest()


def record(db, actor, kind, **data):
    row = db.execute("SELECT digest FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
    event = json.dumps(dict(ts=time.time(), actor=actor, kind=kind, **data),sort_keys=True)
    db.execute("INSERT INTO audit(event,digest) VALUES (?,?)",
               (event, chain(row[0] if row else "", event)))


def trader(identity):
    name, u = identity
    if u["role"] != "trader":
        raise HTTPException(403, "Trader access required")
    return name, hashlib.sha256(u["key"].encode()).hexdigest()


class Ticket(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    symbol: Literal["SPY","QQQ","AAPL","MSFT","TLT"]
    qty: int = Field(strict=True, ge=1, le=10)
    cents: int = Field(strict=True, ge=100, le=100000)


@api.post("/orders")
def submit(ticket: Ticket, identity=Depends(principal)):
    owner, account = trader(identity)
    oid, body = str(ticket.id), ticket.model_dump_json()
    with transaction() as db:
        old = db.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
        if old:
            if (old["owner"],old["account"],old["ticket"]) != (owner,account,body):
                raise HTTPException(409, "Conflicting client ID")
            return {"id":oid,"status":old["status"]}
        used = db.execute("""SELECT coalesce(sum(json_extract(ticket,'$.qty')*
            json_extract(ticket,'$.cents')),0) FROM orders WHERE account=?
            AND (created>=? OR status NOT IN ('filled','expired','rejected','canceled'))""",
            (account,time.time()-86400)).fetchone()[0]
        if db.execute("SELECT 1 FROM paused WHERE owner=?", (owner,)).fetchone():
            reason = "Suspended"
        elif ticket.qty*ticket.cents > 100000 or used+ticket.qty*ticket.cents > 500000:
            reason = "Paper notional limit"
        else:
            db.execute("INSERT INTO orders(id,owner,account,ticket,status,created) VALUES(?,?,?,?,?,?)",
                       (oid,owner,account,body,"queued",time.time()))
            record(db,owner,"queued",ticket=json.loads(body))
            return {"id":oid,"status":"queued"}
        record(db,owner,"denied",reason=reason,ticket=json.loads(body))
    raise HTTPException(409,reason)


@api.get("/orders")
def orders(identity=Depends(principal)):
    owner,account = trader(identity)
    with transaction() as db:
        return [dict(r) for r in db.execute("""SELECT id,ticket,status,cancel,filled,average,created,checked
            FROM orders WHERE owner=? AND account=? ORDER BY created DESC""",(owner,account))]


@api.delete("/orders/{order_id}")
def cancel(order_id: UUID, identity=Depends(principal)):
    owner, account = trader(identity)
    oid = str(order_id)
    with transaction() as db:
        row = db.execute("SELECT status FROM orders WHERE id=? AND owner=? AND account=?",
                         (oid,owner,account)).fetchone()
        if not row:
            raise HTTPException(404,"Unknown order")
        if row[0] in DONE:
            return {"status":row[0]}
        status = "canceled" if row[0]=="queued" else row[0]
        db.execute("UPDATE orders SET cancel=1,status=? WHERE id=?",(status,oid))
        record(db,owner,"cancel_intent",id=oid,status=status)
        return {"status":status,"cancel":True}


@api.post("/halt")
def halt(identity=Depends(principal)):
    owner,_ = trader(identity)
    with transaction() as db:
        db.execute("INSERT OR IGNORE INTO paused VALUES(?)",(owner,))
        db.execute("""UPDATE orders SET cancel=1,status=CASE WHEN status='queued'
            THEN 'canceled' ELSE status END WHERE owner=? AND status NOT IN
            ('filled','expired','rejected','canceled')""",(owner,))
        record(db,owner,"halt_and_request_cancel")
    return {"paused":True}


@api.post("/resume")
def resume(identity=Depends(principal)):
    owner,_ = trader(identity)
    with transaction() as db:
        db.execute("DELETE FROM paused WHERE owner=?",(owner,))
        record(db,owner,"resume")
    return {"paused":False}


@api.get("/audit")
def audit(identity=Depends(principal)):
    if identity[1]["role"] != "auditor":
        raise HTTPException(403,"Read-only auditor required")
    with transaction() as db:
        events = [dict(r) for r in db.execute("SELECT * FROM audit ORDER BY seq")]
    prev = ""
    for i,r in enumerate(events,1):
        if r["seq"]!=i or chain(prev,r["event"])!=r["digest"]:
            raise HTTPException(500,"Journal verification failed")
        prev = r["digest"]
    return {"verified": True}


@api.get("/health")
def health(identity=Depends(principal)):
    with transaction() as db:
        row = db.execute("SELECT ts FROM heartbeat WHERE id=1").fetchone()
    if not row or time.time()-row[0]>30:
        raise HTTPException(503,"Worker heartbeat stale")
    return {"worker":"active","mode":"paper"}


def tick(client):
    now = time.time()
    with transaction() as db:
        db.execute("INSERT OR REPLACE INTO heartbeat VALUES(1,?)",(now,))
        r = db.execute("""SELECT * FROM orders WHERE status NOT IN
            ('filled','expired','rejected','canceled') AND checked<? ORDER BY checked,created LIMIT 1""",
            (now-5,)).fetchone()
        if not r:
            return
        oid, owner = r["id"],r["owner"]
        db.execute("UPDATE orders SET checked=? WHERE id=?",(now,oid))
        u = users().get(owner)
        if not u or hashlib.sha256(u.get("key","").encode()).hexdigest()!=r["account"]:
            logging.warning("Paper identity unavailable for %s",oid)
            return
        send = r["status"]=="queued"
        if send:
            if now-r["created"]>60 or r["cancel"]:
                db.execute("UPDATE orders SET status='expired' WHERE id=?",(oid,))
                record(db,owner,"expired_before_send",id=oid)
                return
            # Commit before network I/O. After uncertainty, only reconcile by ID.
            db.execute("UPDATE orders SET status='unconfirmed' WHERE id=?",(oid,))
            record(db,owner,"dispatch_started",id=oid)
    headers = {"APCA-API-KEY-ID":u["key"],"APCA-API-SECRET-KEY":u["secret"]}
    if send:
        t = json.loads(r["ticket"])
        response = client.post(PAPER+"/orders",headers=headers,json={
            "symbol":t["symbol"],"qty":str(t["qty"]),"side":"buy","type":"limit",
            "limit_price":format(t["cents"]/100,".2f"),"time_in_force":"day","client_order_id":oid})
    else:
        response = client.get(PAPER+"/orders:by_client_order_id",headers=headers,
                              params={"client_order_id":oid})
    if send and response.status_code in (400,403,422):
        # Even an apparent rejection can be a duplicate ID. Preserve uncertainty.
        with transaction() as db:
            record(db,owner,"submission_error",id=oid,code=response.status_code)
    response.raise_for_status()
    result = response.json()
    if result["client_order_id"]!=oid:
        raise ValueError("Broker ID mismatch")
    status = result["status"]
    filled, avg = result["filled_qty"],result.get("filled_avg_price")
    with transaction() as db:
        if send or (status,filled,avg)!=(r["status"],r["filled"],r["average"]):
            db.execute("UPDATE orders SET status=?,filled=?,average=? WHERE id=?",
                       (status,filled,avg,oid))
            record(db,owner,"broker_update",id=oid,status=status,filled=filled,average=avg)
        cancel = db.execute("SELECT cancel FROM orders WHERE id=?",(oid,)).fetchone()[0]
    if cancel and status not in DONE|{"pending_cancel"}:
        client.delete(PAPER+"/orders/"+str(UUID(result["id"])),headers=headers).raise_for_status()
        with transaction() as db:
            record(db,owner,"cancel_requested",id=oid)


@contextlib.contextmanager
def leader():
    with (ROOT/"worker.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield


def worker():
    users()
    while True:
        try:
            with leader(), httpx.Client(timeout=5,follow_redirects=False,trust_env=False) as client:
                while True:
                    try:
                        tick(client)
                    except (httpx.HTTPError,ValueError,KeyError,TypeError) as exc:
                        logging.warning("Paper reconciliation pending (%s)",type(exc).__name__)
                    time.sleep(1)
        except BlockingIOError:
            time.sleep(2)


if __name__=="__main__":
    worker()
