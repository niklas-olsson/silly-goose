#!/usr/bin/env python3
"""Compare a persistent SQLite reader's snapshot with a fresh connection."""
import argparse
import json
import os
from pathlib import Path
import socket
import sqlite3
import sys


def service_result(path):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(5)
        client.connect(path)
        data = b""
        while not data.endswith(b"\n"):
            part = client.recv(4096)
            if not part:
                break
            data += part
    return json.loads(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", action="store_true")
    args = parser.parse_args()
    database = Path(os.environ["RELEASE_SQLITE_DATABASE"])
    service = service_result(os.environ["RELEASE_SQLITE_SOCKET"])
    fresh = sqlite3.connect("file:{}?mode=ro".format(database), uri=True)
    try:
        current = fresh.execute("SELECT value FROM report").fetchone()[0]
        journal_mode = fresh.execute("PRAGMA journal_mode").fetchone()[0]
    finally:
        fresh.close()
    value = service["value"]
    if not value or any(character in value for character in "\r\n\x00"):
        raise ValueError("SQLite report must be one line")
    if args.evidence:
        ready = json.loads(Path(os.environ["RELEASE_SQLITE_READY"]).read_text(encoding="utf-8"))
        print(json.dumps({"service": service, "fresh_value": current, "fresh_journal_mode": journal_mode, "ready": ready}, sort_keys=True))
    else:
        print(value)


if __name__ == "__main__":
    sys.exit(main())
