import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import tape
import iex_feed as f


@unittest.skipUnless(Path(f.__file__).with_name("quote_engine.so").exists(),"Build quote engine")
class TapeTest(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as d, patch.object(f,"WATCH",("AMD",)), patch.object(f,"engine",None):
            f.configure()
            rec=tape.Recorder(Path(d))
            stamp="2026-12-16T15:00:00Z"
            now=f.controls.stamp(stamp)+.125
            with patch.object(f,"recorder",rec):
                f.reset("Connected")
                f.event(dict(T="t",S="AMD",t=stamp,p=50,s=5),now)
                f.WATCH=("SPY",)
                f.reset("Switch")
                f.event(dict(T="t",S="SPY",t=stamp,p=101,s=20),now)
                f.event({"T":"q","S":"SPY","t":stamp,"bp":100,"ap":102,"bs":3,"as":1,"extra":"ignored"},now)
                v=(f.ct.c_double*3)()
                self.assertTrue(f.engine.read_quote(0,v))
                rec.close()
            self.assertEqual(rec.path.stat().st_mode & 0o777,0o600)
            data=rec.path.read_bytes()
            self.assertNotIn(b"ignored",data)
            result=tape.replay(rec.path,10)
            self.assertEqual(result["events"],3)
            self.assertEqual(result["segments"],2)
            self.assertEqual(list(result["final_quotes"]["SPY"].values()),list(v))
            self.assertEqual(result["final_trades"],{"SPY":(now-.125,101,20)})
            for bad in [data.replace(b"101",b"102"),data.splitlines()[0]+b"\n"]:
                rec.path.write_bytes(bad)
                with self.assertRaises(ValueError):
                    tape.replay(rec.path)
            f.reset("Done")

    def test_size_cap(self):
        with tempfile.TemporaryDirectory() as d:
            rec=tape.Recorder(Path(d),limit=512)
            for _ in range(100):
                rec.submit({"reset":["AMD"]})
            rec.close()
            self.assertLessEqual(rec.path.stat().st_size,512)
            self.assertEqual(rec.status,"Stopped at file limit")
