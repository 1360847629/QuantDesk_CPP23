"""Provision a local bearer token once. Keep stdout private."""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets

parser = argparse.ArgumentParser()
parser.add_argument("name")
parser.add_argument("role",choices=["auditor","trader"])
args = parser.parse_args()
if not re.fullmatch("[a-z][a-z0-9_]{0,31}",args.name):
    parser.error("Use a lowercase username")
os.umask(0o077)
root = Path(os.environ["QD_DIR"])
(root/"state").mkdir(parents=True,exist_ok=True)
path = root/"users.json"
cfg = json.loads(path.read_text()) if path.exists() else {}
if args.name in cfg:
    parser.error("Name already exists")
token = secrets.token_urlsafe(32)
user = dict(role=args.role,sha256=hashlib.sha256(token.encode()).hexdigest())
if args.role=="trader":
    user.update(key=getpass.getpass("Alpaca paper key ID: ").strip(),
                secret=getpass.getpass("Alpaca paper secret: ").strip())
    if not user["key"] or not user["secret"] or any(x.get("key")==user["key"] for x in cfg.values()):
        parser.error("Missing or duplicate paper credentials")
cfg[args.name]=user
temp = root/"users.new"
with temp.open("x") as out:
    json.dump(cfg,out)
os.replace(temp,path)
print(token)
