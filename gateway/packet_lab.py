"""Replay private recordings through local UDP and simulate one next-quote IOC."""
import argparse
import ctypes
import hashlib
import json
import math
import os
from pathlib import Path
import socket
import struct
import time

# Classic little-endian PCAP with USER0 datagram payloads. No invented IP headers.
HEADER = struct.pack("<IHHIIII",0xa1b2c3d4,2,4,0,0,65535,147)
RECORD = struct.Struct("<IIII")
LIMIT = 40*1024*1024


def packets(path):
    if path.stat().st_size>LIMIT:
        raise ValueError("File too large")
    with path.open("rb") as src:
        head=src.read(len(HEADER))
        if head==HEADER:
            while h:=src.read(RECORD.size):
                if len(h)!=RECORD.size:
                    raise ValueError("Short PCAP header")
                _,_,n,original=RECORD.unpack(h)
                if not 0<n<=65507 or n!=original:
                    raise ValueError("Invalid PCAP length")
                payload=src.read(n)
                if len(payload)!=n:
                    raise ValueError("Truncated datagram")
                yield payload
            return
        src.seek(0)
        digest=hashlib.sha256()
        for i,line in enumerate(src):
            if line.startswith(b"{"):
                footer=json.loads(line)
                if (footer.get("version")!=1 or footer.get("records")!=i or
                    footer.get("sha256")!=digest.hexdigest() or src.read(1)):
                    raise ValueError("Invalid recording")
                return
            digest.update(line)
            yield line.rstrip(b"\n")
        raise ValueError("Unfinished recording")


class IOC:
    def __init__(self,symbol,side,qty,limit):
        if side not in ("buy","sell") or not 0<qty<=1000000 or not math.isfinite(limit) or limit<=0:
            raise ValueError("Invalid simulated order")
        self.symbol,self.side,self.qty,self.limit=symbol,side,qty,limit
        self.result={"status":"no valid quote","filled":0,"cancelled":qty}

    def match(self,bid,ask,bs,az):
        buy=self.side=="buy"
        price=ask if buy else bid
        crosses=self.limit>=ask if buy else self.limit<=bid
        available=int((az if buy else bs)*100)
        size=min(self.qty,available) if crosses else 0
        self.result=dict(status="filled" if size==self.qty else "partial" if size else "cancelled",
                         filled=size,cancelled=self.qty-size,price=price if size else None)


def run(source,order,capture=None,cpu=None):
    import iex_feed as f
    import watchlist
    # Check integrity before starting any simulation or creating output.
    total=sum(1 for _ in packets(source))
    if not total:
        raise ValueError("Empty input")
    f.configure()
    if cpu is not None:
        if cpu not in os.sched_getaffinity(0) or not f.engine.pin_worker(cpu):
            raise ValueError("Worker CPU unavailable")
    times=[]
    matched=False
    symbols=()
    v=(ctypes.c_double*3)()
    size=len(HEADER)
    from contextlib import ExitStack
    with ExitStack() as stack:
        rx,tx=[stack.enter_context(socket.socket(socket.AF_INET,socket.SOCK_DGRAM)) for _ in range(2)]
        for sock in (rx,tx):
            sock.bind(("127.0.0.1",0))
            sock.settimeout(2)
        rx.connect(tx.getsockname())
        tx.connect(rx.getsockname())
        if capture:
            out=stack.enter_context(os.fdopen(os.open(capture,os.O_WRONLY|os.O_EXCL|os.O_CREAT,0o600),"wb"))
            out.write(HEADER)
        for payload in packets(source):
            start=time.perf_counter_ns()
            tx.send(payload)
            raw=rx.recv(65535)
            received=time.time_ns()
            if raw!=payload:
                raise ValueError("Unexpected datagram")
            _,data=json.loads(raw)
            if isinstance(data,dict):
                symbols=f.WATCH=watchlist.validate(data["reset"])
                f.reset("Offline simulation")
            else:
                now,m=data
                if not symbols or m["S"] not in symbols or m["T"] not in ("q","t"):
                    raise ValueError("Invalid event")
                before=f.count
                f.event(m,now)
                s=m["S"]
                if m["T"]=="q" and f.count>before:
                    if not f.engine.read_quote(symbols.index(s),v):
                        raise ValueError("Quote missing")
                    if not matched and s==order.symbol:
                        order.match(*f.quotes[s][1:])
                        matched=True
                        order.result["decision_us"]=(time.perf_counter_ns()-start)/1000
                    times.append((time.perf_counter_ns()-start)/1000)
            if capture:
                n=len(raw)
                size+=RECORD.size+n
                if size>LIMIT:
                    raise ValueError("Capture size ceiling reached")
                out.write(RECORD.pack(received//10**9,received//1000%10**6,n,n)+raw)
    times.sort()
    stats={str(p):round(times[math.ceil(len(times)*p/100)-1],3) for p in (50,90,99,99.9)} if times else {}
    return dict(datagrams=total,quotes=len(times),local_quote_us=stats,simulated_ioc=order.result)


if __name__=="__main__":
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path)
    parser.add_argument("--capture",type=Path)
    parser.add_argument("--cpu",type=int)
    parser.add_argument("--symbol",required=True)
    parser.add_argument("--side",choices=["buy","sell"],required=True)
    parser.add_argument("--qty",type=int,required=True)
    parser.add_argument("--limit",type=float,required=True)
    a=parser.parse_args()
    print(json.dumps(run(a.input,IOC(a.symbol.upper(),a.side,a.qty,a.limit),a.capture,a.cpu),indent=2))
