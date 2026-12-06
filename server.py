"""Local HTTP adapter. The numerical backtest runs only in the C++ executable."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
import argparse,json,subprocess,tempfile,threading
ROOT=Path(__file__).resolve().parent
ENGINE=ROOT/'build'/('engine.exe' if __import__('os').name=='nt' else 'engine')
GATE=threading.BoundedSemaphore(2)
class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*a,**k):super().__init__(*a,directory=str(ROOT/'web'),**k)
 def reply(self,status,obj):
  b=json.dumps(obj,allow_nan=False).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 def do_POST(self):
  if self.path!='/api/backtest':return self.reply(404,{'error':'Not found'})
  if not GATE.acquire(blocking=False):return self.reply(429,{'error':'Two analyses already running; try again shortly'})
  tmp=None
  try:
   size=int(self.headers.get('Content-Length',0))
   if size<=0 or size>32*1024*1024:return self.reply(413,{'error':'Request limit is 32 MiB; use the CLI for larger data'})
   body=json.loads(self.rfile.read(size));csv=body.get('csv')
   asset = body.get('asset', 'stock')
   datasets = {'stock': 'demo.csv', 'crypto': 'crypto.csv'}
   if asset not in datasets:
    raise ValueError('Choose stock or crypto for a price backtest')
   path = ROOT / 'data' / datasets[asset]
   if csv is not None:
    if not isinstance(csv,str):raise ValueError('CSV must be text')
    with tempfile.NamedTemporaryFile(mode='w',suffix='.csv',delete=False) as f:f.write(csv);tmp=Path(f.name)
    path=tmp
   args=[str(ENGINE),str(path),str(int(body.get('fast',20))),str(int(body.get('slow',80))),str(float(body.get('capital',100000))),str(float(body.get('fee',2))),str(float(body.get('slippage',1))),str(float(body.get('periods',98280)))]
   args.append(str(body.get('strategy','crossover')))
   result=subprocess.run(args,capture_output=True,text=True,timeout=60)
   if result.returncode:raise ValueError(result.stderr.strip())
   self.reply(200,json.loads(result.stdout))
  except subprocess.TimeoutExpired:self.reply(408,{'error':'Analysis exceeded 60 seconds; use the CLI'})
  except (ValueError,TypeError,OverflowError) as e:self.reply(400,{'error':str(e)})
  except OSError:self.reply(500,{'error':'C++ engine unavailable; build it using the README instructions'})
  finally:
   if tmp:tmp.unlink(missing_ok=True)
   GATE.release()
if __name__=='__main__':
 parser = argparse.ArgumentParser()
 parser.add_argument('--port', type=int, default=8765)
 parser.add_argument('--open', action='store_true', help='Open the dashboard in your browser')
 args = parser.parse_args()
 with ThreadingHTTPServer(('127.0.0.1', args.port), Handler) as server:
  url = f'http://127.0.0.1:{server.server_port}'
  print(f'QuantDesk: {url}', flush=True)
  if args.open:
   import webbrowser
   threading.Timer(0.25, webbrowser.open, args=(url,)).start()
  server.serve_forever()
