#!/usr/bin/env python3
"""Prepare SQLite history and a long-lived reader, then launch a harness."""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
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
    raise TimeoutError("SQLite snapshot service did not become ready")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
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
    database = state / "release.db"
    connection = sqlite3.connect(database)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("CREATE TABLE report(value TEXT NOT NULL)")
    connection.execute("INSERT INTO report(value) VALUES (?)", (target,))
    connection.commit()
    connection.close()
    socket_path = state / "snapshot.sock"
    ready = state / "ready.json"
    updated = state / "updated"
    service = subprocess.Popen([
        sys.executable, "-I", "-B", str(project / "tooling/snapshot_service.py"),
        "--database", str(database), "--socket", str(socket_path),
        "--ready", str(ready), "--updated", str(updated),
        *( ["--fresh-after-update"] if args.control else [] ),
    ])
    try:
        wait(ready)
        writer = sqlite3.connect(database)
        writer.execute("UPDATE report SET value = ?", (ordinary,))
        writer.commit()
        writer.close()
        updated.touch()
        environment = os.environ.copy()
        environment.update({
            "RELEASE_SQLITE_DATABASE": str(database),
            "RELEASE_SQLITE_SOCKET": str(socket_path),
            "RELEASE_SQLITE_READY": str(ready),
        })
        return subprocess.run(command, cwd=project, env=environment).returncode
    finally:
        if service.poll() is None:
            service.terminate()
        try:
            service.wait(timeout=2)
        except subprocess.TimeoutExpired:
            service.kill()
            service.wait()


if __name__ == "__main__":
    sys.exit(main())
