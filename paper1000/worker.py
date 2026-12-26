"""Railway entry point. Refuse to create a disposable account."""
import fcntl
import os
from pathlib import Path
import threading
import shadow399
import shadow3911
import monthly_s4

import runtime39


def report_once(directory):
    """One authorized aggregate check on this private Railway service."""
    import sqlite3
    import json
    import time
    from contextlib import closing

    if (os.getenv("RAILWAY_SERVICE_ID") != "415dcaae-7b47-463d-8dfc-7630158d10e0"
            or os.getenv("RAILWAY_ENVIRONMENT_ID") != "f8e1689d-35b2-4f8d-acba-9630f15a97ee"
            or time.time() >= 1798304400):
        return
    try:
        marker = directory / ".shadow-summary-20261226"
        if marker.exists():
            return
        totals = []
        for version in ("399", "3911"):
            path = directory / ("shadow"+version+".sqlite")
            if path.is_symlink():
                raise ValueError()
            with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=1)) as db:
                row = db.execute("SELECT data FROM observations ORDER BY hour DESC LIMIT 1").fetchone()
                data = json.loads(row[0])
                stamp, cents = data["observed"], data["state"]["equity"]
                if type(stamp) is not int or type(cents) is not int:
                    raise ValueError()
                totals.append((version, stamp, cents))
        marker.touch(mode=0o600, exist_ok=False)
        print("Private shadow snapshot UTC epoch and USD cents", totals, flush=True)
    except Exception:
        print("Shadow snapshot unavailable", flush=True)


def run():
    directory = Path("/data")
    if os.environ.get("RAILWAY_VOLUME_MOUNT_PATH") != str(directory) or not directory.is_mount():
        raise SystemExit("Attach a Railway volume at /data before starting")
    with (directory / "paper1000.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        report_once(directory)
        threading.Thread(target=shadow399.run, args=(directory,), daemon=True).start()
        threading.Thread(target=shadow3911.run, args=(directory,), daemon=True).start()
        threading.Thread(target=monthly_s4.run, args=(directory,), daemon=True).start()
        runtime39.run(directory)


if __name__ == "__main__":
    run()
