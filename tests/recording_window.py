"""A small stand-in for scrcpy that finalizes its file only on a graceful close."""

import os
import signal
import sys
import time
from pathlib import Path
from threading import Event


def main():
    if "--no-window" not in sys.argv:
        # Stand in for an independent mirror, which outlives capture segments.
        time.sleep(30)
        return 1
    path = Path(next(arg.split("=", 1)[1] for arg in sys.argv if arg.startswith("--record=")))
    stopped = Event()
    signal.signal(signal.SIGINT if os.name == "nt" else signal.SIGTERM, lambda *_: stopped.set())
    path.write_bytes(b"started")
    deadline = time.monotonic() + 10
    while not stopped.wait(0.05):
        if time.monotonic() > deadline:
            return 1
    path.write_bytes(b"finalized")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
