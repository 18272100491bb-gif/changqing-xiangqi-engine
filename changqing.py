#!/usr/bin/env python3
"""Public default entrypoint; isolate the pinned runtime from historical imports."""
from pathlib import Path
import subprocess
import sys

def main():
    runtime = Path(__file__).resolve().parent / "engine"
    return subprocess.call([sys.executable, "-E", str(runtime / "changqing_cli.py"), *sys.argv[1:]], cwd=runtime)

if __name__ == "__main__":
    raise SystemExit(main())
