"""Exercise the running services without relying on external data feeds."""
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

import grpc
from google.protobuf.struct_pb2 import Struct

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research"))
from lab_pb2_grpc import LabStub


def fetch(path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = Request("http://127.0.0.1:8010" + path, data=data,
                  headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=15) as response:
        return response.read()


assert json.loads(fetch("/api/health"))["backtest_ready"]
assert b"QuantDesk" in fetch("/") and b"QuantDesk" in fetch("/terminal/")
for asset in ("stock", "crypto"):
    assert json.loads(fetch("/api/backtest", {"asset": asset}))["rows"] > 0
bond = {"mode": "Bonds", "values": ["5", "5", "10"]}
price = json.loads(fetch("/calculate", bond))["metrics"]["Price"]
assert abs(price - 100) < 1e-8
msg = Struct()
msg.update(bond)
with grpc.insecure_channel("127.0.0.1:50051") as channel:
    reply = LabStub(channel).Calculate(msg, timeout=5)
    assert abs(reply["metrics"]["Price"] - price) < 1e-8
print("QuantDesk cloud checks passed: dashboard, stock, crypto, REST and gRPC")
