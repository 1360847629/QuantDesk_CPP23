import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import packet_lab as lab
import tape
import iex_feed as f


class Simulation(unittest.TestCase):
    def test_ioc(self):
        for side,limit,qty,filled in [("sell",100,250,200),("buy",101,4,0),("buy",102,5,5)]:
            order=lab.IOC("AMD",side,qty,limit)
            order.match(100,102,2,1)
            self.assertEqual(order.result["filled"],filled)
            self.assertEqual(order.result["cancelled"],qty-filled)

    @unittest.skipUnless(Path(f.__file__).with_name("quote_engine.so").exists(),"Build native engine")
    def test_pcap(self):
        with tempfile.TemporaryDirectory() as d,patch.object(f,"engine",None),patch.object(f,"WATCH",("AMD",)):
            r=tape.Recorder(Path(d))
            r.submit({"reset":["AMD"]})
            for ask in (102,101):
                r.tick(dict(T="q",S="AMD",t="2026-01-01T00:00:00Z",bp=100,ap=ask,bs=2,**{"as":1}),1767225600.)
            r.close()
            cap=Path(d)/"data.pcap"
            a=lab.run(r.path,lab.IOC("AMD","buy",150,102),cap)
            b=lab.run(cap,lab.IOC("AMD","buy",150,102))
            for result in (a,b):
                self.assertEqual(result["quotes"],2)
                self.assertEqual(result["simulated_ioc"]["price"],102)
                self.assertEqual(result["simulated_ioc"]["filled"],100)
            self.assertEqual(list(lab.packets(cap)),list(lab.packets(r.path)))
            cap.write_bytes(cap.read_bytes()[:-1])
            with self.assertRaises(ValueError):
                list(lab.packets(cap))
            f.reset("Done")
