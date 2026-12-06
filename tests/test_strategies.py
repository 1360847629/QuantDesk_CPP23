import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import unittest
import os

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / 'build' / ('engine.exe' if os.name == 'nt' else 'engine')

class SignalTests(unittest.TestCase):
    def test_delayed_fills(self):
        # With a three-bar window the dip at index 2 triggers reversion.
        # Momentum first turns positive at index 4 and negative at index 6.
        prices = [100, 100, 80, 81, 110, 120, 90, 95]
        with TemporaryDirectory() as directory:
            csv = Path(directory) / 'fixture.csv'
            csv.write_text('date,close\n' + ''.join(f'{i},{price}\n' for i, price in enumerate(prices)))
            for strategy, expected in [('reversion', [('3','BUY'), ('5','SELL'), ('7','BUY')]),
                                       ('momentum', [('5','BUY'), ('7','SELL')])]:
                result = subprocess.check_output([str(ENGINE), str(csv), '1', '3', '1000', '0', '0', '252', strategy])
                fills = json.loads(result)['recent_trades']
                self.assertEqual([(f['date'], f['side']) for f in fills], expected)

if __name__ == '__main__':
    unittest.main()
