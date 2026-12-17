"""Bounded private capture. Replay runs in a separate offline process."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import queue
import tempfile
import threading
import time

ROOT = Path.home()/".quantdesk"/"recordings"
LIMIT = 32*1024*1024


class Recorder:
    def __init__(self, root=ROOT, limit=LIMIT):
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.file = tempfile.NamedTemporaryFile(dir=root, prefix="iex-", suffix=".jsonl", delete=False)
        self.path = Path(self.file.name)
        self.limit = limit
        self.pending = queue.Queue(8192)
        self.start = time.monotonic_ns()
        self.status = "Recording"
        self.guard = threading.Lock()
        self.writer = threading.Thread(target=self.write, daemon=True)
        self.writer.start()

    def submit(self, data):
        with self.guard:
            if self.status != "Recording":
                return
            try:
                self.pending.put_nowait([time.monotonic_ns()-self.start, data])
            except queue.Full:
                self.status = "Stopped at queue limit"

    def tick(self, m, now):
        keys = ("bp","ap","bs","as") if m["T"]=="q" else ("p","s")
        self.submit([now,{k:m[k] for k in ("S","T","t",*keys)}])

    def close(self):
        with self.guard:
            if self.status == "Recording":
                self.status = "Closed"
        self.writer.join()

    def write(self):
        digest = hashlib.sha256()
        size = n = 0
        try:
            with self.file as out:
                while True:
                    try:
                        item = self.pending.get(timeout=.1)
                    except queue.Empty:
                        with self.guard:
                            if self.status != "Recording" and self.pending.empty():
                                break
                        continue
                    line = json.dumps(item,allow_nan=False,separators=(",",":")).encode()+b"\n"
                    if size+len(line)+256 > self.limit:
                        self.status = "Stopped at file limit"
                        break
                    out.write(line)
                    digest.update(line)
                    n += 1
                    size += len(line)
                    if n%512 == 0:
                        out.flush()
                out.write(json.dumps(dict(version=1, records=n, sha256=digest.hexdigest(),
                                          status=self.status)).encode()+b"\n")
        except (OSError,ValueError,TypeError):
            self.status = "Recording failed"


def replay(path, speed=0):
    import iex_feed as f
    import watchlist
    if not math.isfinite(speed) or speed<0 or path.stat().st_size>LIMIT:
        raise ValueError("Invalid speed or file size")
    digest = hashlib.sha256()
    records = ticks = segments = last = 0
    f.configure()
    start = time.monotonic()
    with path.open("rb") as src:
        for line in src:
            row = json.loads(line)
            if isinstance(row,dict):
                if (row.get("version")!=1 or row.get("records")!=records or
                    row.get("sha256")!=digest.hexdigest() or src.read(1)):
                    raise ValueError("Recording integrity check failed")
                break
            digest.update(line)
            records += 1
            ns,data = row
            if not isinstance(ns,int) or ns<last:
                raise ValueError("Invalid capture clock")
            last = ns
            if speed:
                time.sleep(max(0,start+ns/1e9/speed-time.monotonic()))
            if isinstance(data,dict):
                f.WATCH = watchlist.validate(data["reset"])
                f.reset("Replay")
                segments += 1
            else:
                if not segments:
                    raise ValueError("Missing initial watchlist")
                now,m = data
                f.event(m,now)
                ticks += 1
        else:
            raise ValueError("Incomplete file. Stop capture cleanly first.")
    values = (f.ct.c_double*3)()
    book = {}
    for i,s in enumerate(f.WATCH):
        if s in f.quotes and f.engine.read_quote(i,values):
            book[s] = dict(spread=values[0],imbalance=values[1],microprice=values[2])
    return dict(status=row["status"],events=ticks,segments=segments,
                final_quotes=book,final_trades=f.trades.copy())


if __name__=="__main__":
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    parser=argparse.ArgumentParser(description="Offline IEX replay")
    parser.add_argument("file",type=Path)
    parser.add_argument("--speed",type=float,default=0,help="0 unlimited, 1 original, 10 tenfold")
    args=parser.parse_args()
    print(json.dumps(replay(args.file,args.speed),indent=2))
