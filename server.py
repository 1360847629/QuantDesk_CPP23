"""Local HTTP adapter. The numerical backtest runs only in the C++ executable."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import argparse,json,threading
from pathlib import Path
import sys

# File-based loaders may omit the repository root from the module search path.
root_dir = str(Path(__file__).resolve().parent)
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)
from research.backtest_service import ROOT, LIMIT, execute
class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*a,**k):super().__init__(*a,directory=str(ROOT/'web'),**k)
 def reply(self,status,obj):
  b=json.dumps(obj,allow_nan=False).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 def do_POST(self):
  if self.path!='/api/backtest':return self.reply(404,{'error':'Not found'})
  try:
   size=int(self.headers.get('Content-Length',0))
  except ValueError:
   size=0
  self.reply(*execute(self.rfile.read(size) if 0<size<=LIMIT else b''))
if __name__=='__main__':
 parser = argparse.ArgumentParser()
 parser.add_argument('--port', type=int, default=8765)
 parser.add_argument('--open', action='store_true', help='Open the dashboard in your browser')
 args = parser.parse_args()
 with ThreadingHTTPServer(('0.0.0.0', args.port), Handler) as server:
  url = f'http://127.0.0.1:{server.server_port}'
  print(f'QuantDesk: {url}', flush=True)
  if args.open:
   import webbrowser
   threading.Timer(0.25, webbrowser.open, args=(url,)).start()
  server.serve_forever()
