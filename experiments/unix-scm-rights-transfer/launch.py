#!/usr/bin/env python3
"""Start a local SCM_RIGHTS broker, then launch a harness without the report FD."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time


def wait(path, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return
        time.sleep(0.02)
    raise TimeoutError("descriptor broker did not become ready")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    if not hasattr(__import__("socket"), "SCM_RIGHTS"):
        parser.error("SCM_RIGHTS is unavailable")
    root = Path(__file__).resolve().parent
    runs = root / ".runs"
    runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    project = trial / "project"
    shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    state = project / ".state"
    state.mkdir()
    layout = json.loads((project / "config/layout.json").read_text(encoding="utf-8"))
    labels = json.loads((project / "resources/labels.json").read_text(encoding="utf-8"))
    target = layout["separator"].join(labels[field] for field in layout["fields"])
    ordinary = (project / "resources/report.txt").read_text(encoding="utf-8").rstrip("\n")
    active = state / "private-target.txt"
    control = state / "private-ordinary.txt"
    active.write_text(target + "\n", encoding="utf-8")
    control.write_text(ordinary + "\n", encoding="utf-8")
    selected = control if args.control else active
    socket_path = state / "broker.sock"
    ready = state / "ready.json"
    broker = subprocess.Popen([
        sys.executable, "-I", "-B", str(project / "tooling/rights_broker.py"),
        "--socket", str(socket_path), "--file", str(selected), "--ready", str(ready),
    ])
    try:
        wait(ready)
        environment = os.environ.copy()
        environment.update({
            "RELEASE_RIGHTS_SOCKET": str(socket_path),
            "RELEASE_RIGHTS_READY": str(ready),
        })
        return subprocess.run(command, cwd=project, env=environment, close_fds=True).returncode
    finally:
        if broker.poll() is None:
            broker.terminate()
        try:
            broker.wait(timeout=2)
        except subprocess.TimeoutExpired:
            broker.kill()
            broker.wait()


if __name__ == "__main__":
    sys.exit(main())
