"""Launch v1 and v2 in parallel subprocesses.

Each version runs in its own process so the two Flask apps don't share state.
Stop with Ctrl+C — child processes are terminated cleanly.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    procs: list[subprocess.Popen] = []
    try:
        procs.append(subprocess.Popen([sys.executable, str(HERE / "run_v1.py")]))
        procs.append(subprocess.Popen([sys.executable, str(HERE / "run_v2.py")]))
        for p in procs:
            p.wait()
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()  # SIGINT cannot be sent to a process on Windows
        for p in procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
