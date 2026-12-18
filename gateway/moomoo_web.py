"""Private single-user browser viewer. No trading endpoints or persistent tokens."""
import hmac
import base64, hashlib, http.client, json, os, re, secrets, time
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlencode, parse_qs, urlsplit
from html import escape

HOST="webapi.moomoo.com"
PORT=8766
NAME=os.getenv("CODESPACE_NAME")
ORIGIN=f"https://{NAME}-{PORT}.app.github.dev" if NAME else f"http://localhost:{PORT}"
CALLBACK=ORIGIN+"/callback"
COOKIE="__Host-qddepth" if NAME else "qddepth"

def post(path,data,token=None):
    form=path=="/oauth2/token"
    headers={"Content-Type":"application/x-www-form-urlencoded" if form else "application/json"}
    if token:
        headers["Authorization"]="Bearer "+token
    conn=http.client.HTTPSConnection(HOST,timeout=10)
    try:
        conn.request("POST",path,urlencode(data) if form else json.dumps(data),headers)
        r=conn.getresponse()
        if r.status!=200 and r.status!=201:
            raise ValueError()
        return json.loads(r.read(1000000))
    finally:
        conn.close()

def start(session):
    session.clear()
    reg=post("/oauth2/register",dict(redirect_uris=[CALLBACK],token_endpoint_auth_method="none",
        grant_types=["authorization_code"],response_types=["code"],client_name="QuantDesk read-only depth",scope="quote:read"))
    verifier=secrets.token_urlsafe(48)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    session.update(state=secrets.token_urlsafe(32),client=reg["client_id"],verifier=verifier,until=time.time()+600)
    return "https://"+HOST+"/oauth2/authorize/confirm?"+urlencode(dict(client_id=session["client"],
        response_type="code",redirect_uri=CALLBACK,state=session["state"],scope="quote:read",
        code_challenge=challenge,code_challenge_method="S256"))

def finish(session,args):
    if time.time()>=session["until"] or args.get("state")!=[session["state"]] or len(args.get("code",[]))!=1:
        raise ValueError()
    req=dict(grant_type="authorization_code",client_id=session["client"],redirect_uri=CALLBACK,
             code=args["code"][0],code_verifier=session["verifier"])
    session.clear()
    result=post("/oauth2/token",req)
    scopes=set(result["scope"].split())
    if "quote:read" not in scopes or any(x!="quote:read" and not x.startswith("accid:") for x in scopes):
        raise ValueError()
    if not result["access_token"]: raise ValueError()
    session.update(token=result["access_token"],until=time.time()+min(7200,int(result["expires_in"])))

def depth(data,code):
    item,=data["data"]
    if item["code"]!=code: raise ValueError()
    parts=[]
    for book in item["books"]:
        venue=escape(str(book.get("exchange") or "Provider"))
        stamp=int(book.get("exchange_data_time_ms") or 0)
        if not -2000<=time.time()*1000-stamp<=15000:
            parts.append(f"<p>{venue} · missing or stale exchange time. Depth hidden.</p>")
            continue
        if any(not book.get(s+"_flag") or len(book[s+"_list"])<2 for s in ("bid","ask")):
            parts.append(f"<p>{venue} · multi-level depth unavailable. Check API permissions.</p>")
            continue
        n=int(book.get("order_volume_precision",0))
        if not 0<=n<=9: raise ValueError()
        tables=[]
        best=[]
        totals=[]
        for side,direction in (("bid",-1),("ask",1)):
            total=0
            prev=None
            rows=""
            for level in book[side+"_list"]:
                p=Decimal(str(level["price"]))
                q=Decimal(str(level["volume"]))/(10**n)
                if not (0<p<10**9 and 0<q<10**13) or (prev is not None and direction*(p-prev)<=0):
                    raise ValueError()
                if prev is None: best.append(p)
                prev=p
                total+=q
                rows+=f"<tr><td>{p:f}</td><td>{q:f}</td><td>{total:f}</td></tr>"
            totals.append(total)
            tables.append(f"<table><tr><th>{side.title()} USD</th><th>Shares</th><th>Total</th></tr>{rows}</table>")
        x,y=totals
        if best[0]>best[1]: raise ValueError()
        parts.append(f"<section data-ts='{stamp}'><h2>{venue}</h2><p>Spread ${best[1]-best[0]:f} · Displayed imbalance {(x-y)/(x+y):+.1%} · {time.strftime('%H:%M:%S UTC',time.gmtime(stamp/1000))}</p><div>{''.join(tables)}</div></section>")
    return "".join(parts) or "No order books returned."

PAGE="""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>QuantDesk · Private depth</title><style>body{color:#edf4ff;background:#080e17;font:16px system-ui;margin:5vh auto;max-width:920px;padding:16px}h2,th{color:#52e2bf}div{display:flex;gap:12px;flex-wrap:wrap}table{background:#101a28;flex:1;text-align:right}td,th{padding:7px}input,button{padding:10px;border:0;border-radius:6px;margin:4px}button{background:#52e2bf;cursor:pointer}</style>
<h1>QuantDesk · US market depth</h1><p>Moomoo / private quotes only · Separate books by feed · No trading</p>"""
LOGIN="""<form method=post action=/connect><button>Connect Moomoo</button></form>
Approve only quote:read. Cancel if payment or additional permissions are requested."""
VIEW="""<form method=post action=/disconnect><button>Disconnect</button></form>
<form id=watch><input aria-label=Ticker maxlength=15 value=AAPL><button>Watch</button></form>
<p id=info></p><article></article><script src=/poll.js></script>"""
JS="""const panel=document.querySelector('article'),info=document.querySelector('#info');
let symbol='AAPL',timer,generation=0;
async function poll(){
 const g=generation;
 try{
  const r=await fetch('/book?t='+encodeURIComponent(symbol),{headers:{'X-Depth':'1'},signal:AbortSignal.timeout(12000)});
  const body=await r.text();if(g!==generation)return;
  if(!r.ok){panel.textContent='';info.textContent='Session or feed unavailable. Reload to reconnect.';return}
  info.textContent=symbol+' · checking every 3 seconds';panel.innerHTML=body;
 }catch{if(g!==generation)return;panel.textContent='';info.textContent='Disconnected. Retrying…'}
 timer=setTimeout(poll,3000)
}
document.querySelector('#watch').onsubmit=e=>{e.preventDefault();symbol=document.querySelector('input').value.trim().toUpperCase();generation++;clearTimeout(timer);panel.textContent='';poll()};
setInterval(()=>panel.querySelectorAll('section').forEach(s=>{if(Date.now()-Number(s.dataset.ts)>15000)s.replaceWith('Stale depth hidden.')}),500);poll()"""

FORM_KEY=secrets.token_bytes(32)

def form_token(sid,path):
    return hmac.digest(FORM_KEY,(sid+":"+path).encode(),"sha256").hex()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send(self,body="",status=200,location=None,cookie=None,js=False):
        self.send_response(status)
        self.send_header("Content-Type",("application/javascript" if js else "text/html")+"; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","same-origin")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        if location:self.send_header("Location",location)
        if cookie:self.send_header("Set-Cookie",COOKIE+"="+cookie+"; Path=/; HttpOnly; SameSite=Lax"+("; Secure" if NAME else ""))
        self.end_headers()
        self.wfile.write(body.encode())
    def do_GET(self):
        url=urlsplit(self.path)
        jar=SimpleCookie(self.headers.get("Cookie",""))
        sid=jar[COOKIE].value if COOKIE in jar else None
        s=self.server.session
        owned=sid and sid==self.server.sid
        if self.command=="POST":
            length=self.headers.get("Content-Length","")
            valid=False
            if (sid and url.path in ("/connect","/disconnect")
                    and self.headers.get("Sec-Fetch-Site","same-origin")=="same-origin"
                    and self.headers.get_content_type()=="application/x-www-form-urlencoded"
                    and length.isdigit() and len(length)<=4 and 0<int(length)<=512):
                fields=parse_qs(self.rfile.read(int(length)).decode("ascii","replace"))
                values=fields.get("csrf",[])
                valid=(len(values)==1 and values[0].isascii() and
                       secrets.compare_digest(values[0],form_token(sid,url.path)))
            if not valid:
                return self.send(PAGE+"Form expired or blocked. <a href='/'>Open a fresh form</a>",403)
        try:
            if self.command=="POST" and url.path=="/connect":
                self.server.sid=secrets.token_urlsafe(32)
                return self.send("",303,start(s),self.server.sid)
            if self.command=="POST" and url.path=="/disconnect" and owned:
                s.clear()
                return self.send("",303,"/")
            if url.path=="/callback" and owned:
                finish(s,parse_qs(url.query))
                return self.send("",303,"/")
            active=owned and s.get("token") and time.time()<s["until"]
            if url.path=="/":
                browser=sid if owned else secrets.token_urlsafe(32)
                token=form_token(browser,"/disconnect" if active else "/connect")
                form=(VIEW if active else LOGIN).replace("</form>",f'<input type="hidden" name="csrf" value="{token}"></form>',1)
                return self.send(PAGE+form,cookie=browser if not owned else None)
            if url.path=="/poll.js":return self.send(JS,js=True)
            if url.path=="/book" and active and self.headers.get("X-Depth")=="1":
                ticker=parse_qs(url.query)["t"][0]
                if not re.fullmatch("[A-Z][A-Z0-9.-]{0,14}",ticker):raise ValueError()
                code="US."+ticker
                return self.send(depth(post("/api/v1.0/quote/order-book",{"code":code},s["token"]),code))
            self.send("",403)
        except Exception:
            self.send(PAGE+"Moomoo request failed. Check authorization and data access. <a href='/'>Return</a>",502)
    do_POST=do_GET

if __name__=="__main__":
    server=HTTPServer(("127.0.0.1",PORT),Handler)
    server.session={}
    server.sid=None
    print(ORIGIN,flush=True)
    server.serve_forever()
