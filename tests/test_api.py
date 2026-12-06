import importlib.util,json,threading,unittest,urllib.request,urllib.error
from pathlib import Path
spec=importlib.util.spec_from_file_location('adapter',Path(__file__).resolve().parents[1]/'server.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
class ApiTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.server=mod.ThreadingHTTPServer(('127.0.0.1',0),mod.Handler);cls.base='http://127.0.0.1:'+str(cls.server.server_port);cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
 @classmethod
 def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.thread.join()
 def post(self,obj):
  return urllib.request.urlopen(urllib.request.Request(self.base+'/api/backtest',data=json.dumps(obj).encode(),headers={'Content-Type':'application/json'}))
 def test_demo(self):
  with self.post({}) as r:d=json.load(r)
  self.assertEqual(d['rows'],2500);self.assertGreater(d['trades'],0)
 def test_upload(self):
  with self.post({'csv':'date,close\n1,1\n2,2\n3,3\n4,4\n','fast':1,'slow':2,'fee':0,'slippage':0}) as r:d=json.load(r)
  self.assertAlmostEqual(d['final_equity'],100000*4/3,places=6)
 def test_error(self):
  with self.assertRaises(urllib.error.HTTPError) as e:self.post({'csv':'wrong\n'})
  self.assertEqual(e.exception.code,400);self.assertIn('error',json.load(e.exception))
 def test_assets(self):
  for path in ['/','/style.css','/app.js']:
   with urllib.request.urlopen(self.base+path) as r:self.assertEqual(r.status,200)
if __name__=='__main__':unittest.main()
