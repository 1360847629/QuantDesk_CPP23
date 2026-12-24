"""Railway entry point. Refuse to create a disposable account."""
import fcntl
import os
from pathlib import Path
import sys

import runtime39


def run():
    directory = Path("/data")
    if os.environ.get("RAILWAY_VOLUME_MOUNT_PATH") != str(directory) or not directory.is_mount():
        raise SystemExit("Attach a Railway volume at /data before starting")
    with (directory / "paper1000.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        runtime39.run(directory)


if __name__ == "__main__":
    run()

