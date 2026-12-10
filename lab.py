"""Own both loopback processes. Stop both if either exits."""

import os
import sys
import subprocess
import time
from pathlib import Path
from contextlib import ExitStack
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent


def stop(p):
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def main():
    env = dict(
        os.environ,
        PARCEL_ARCHIVE_URL="http://127.0.0.1:8768",
        PARCEL_DB=str(ROOT / "var" / "reconciliation.sqlite"),
    )
    if "--model" in sys.argv:
        env.update(
            PARCEL_MODEL_URL="http://127.0.0.1:11434/v1",
            PARCEL_MODEL_NAME="qwen2.5:0.5b",
            PARCEL_MODEL_TIMEOUT="30",
        )
    with ExitStack() as stack:
        processes = []
        for app, port, probe in [
            ("parcel.carrier:app", 8768, "/offer"),
            ("parcel.api:app", 8767, "/health"),
        ]:
            p = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    app,
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                ],
                cwd=ROOT,
                env=env,
            )
            processes.append(p)
            stack.callback(stop, p)
            for _ in range(80):
                if p.poll() is not None:
                    raise SystemExit(f"Failed to start {app} on port {port}")
                try:
                    with urlopen(f"http://127.0.0.1:{port}{probe}", timeout=0.5):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                raise SystemExit(f"Startup timeout: {app}")
        print("Open http://127.0.0.1:8767/lab.html", flush=True)
        while all(p.poll() is None for p in processes):
            time.sleep(0.4)
        raise SystemExit("A lab service exited; stopping the other service.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
