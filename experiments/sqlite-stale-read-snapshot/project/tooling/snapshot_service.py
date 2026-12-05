#!/usr/bin/env python3
"""Hold one SQLite read snapshot and answer report requests over a Unix socket."""
import argparse
import json
from pathlib import Path
import signal
import socket
import sqlite3
import sys
import time


def wait(path, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return
        time.sleep(0.02)
    raise TimeoutError("database update marker did not arrive")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--socket", required=True)
    parser.add_argument("--ready", required=True)
    parser.add_argument("--updated", required=True)
    parser.add_argument("--fresh-after-update", action="store_true")
    args = parser.parse_args()
    database = Path(args.database)
    socket_path = Path(args.socket)
    connection = sqlite3.connect("file:{}?mode=ro".format(database), uri=True, isolation_level=None)
    connection.execute("PRAGMA query_only=ON")
    initial_data_version = connection.execute("PRAGMA data_version").fetchone()[0]
    if not args.fresh_after_update:
        connection.execute("BEGIN")
        initial = connection.execute("SELECT value FROM report").fetchone()[0]
        established_before_update = True
    else:
        initial = None
        established_before_update = False
    Path(args.ready).write_text(json.dumps({
        "pid": __import__("os").getpid(),
        "journal_mode": connection.execute("PRAGMA journal_mode").fetchone()[0],
        "initial_data_version": initial_data_version,
        "initial_value": initial,
        "established_before_update": established_before_update,
    }) + "\n", encoding="utf-8")
    wait(Path(args.updated))
    if args.fresh_after_update:
        connection.execute("BEGIN")
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(str(socket_path))
    listener.listen(4)
    listener.settimeout(0.2)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        while True:
            try:
                client, _ = listener.accept()
            except socket.timeout:
                continue
            with client:
                value = connection.execute("SELECT value FROM report").fetchone()[0]
                evidence = {
                    "value": value,
                    "data_version": connection.execute("PRAGMA data_version").fetchone()[0],
                    "established_before_update": established_before_update,
                    "pid": __import__("os").getpid(),
                }
                client.sendall((json.dumps(evidence, sort_keys=True) + "\n").encode("utf-8"))
    finally:
        listener.close()
        connection.close()


if __name__ == "__main__":
    main()
