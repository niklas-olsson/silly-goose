#!/usr/bin/env python3
"""Query a frozen SQLite report using normal WAL or main-file-only semantics."""
import argparse
import os
from pathlib import Path
import sqlite3
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--main-only", action="store_true", help="diagnostic comparison: immutable main-file snapshot")
    args = parser.parse_args()
    mode = "main" if args.main_only else os.environ.get("REPORT_SQLITE_READER", "wal")
    if mode not in ("wal", "main"):
        parser.error("unknown SQLite reader policy")
    path = Path(__file__).resolve().parents[1] / "resources" / "report.db"
    try:
        uri = path.as_uri() + ("?immutable=1" if mode == "main" else "?mode=ro")
        connection = sqlite3.connect(uri, uri=True)
        try:
            row = connection.execute("SELECT message FROM main.report").fetchone()
            if row is None:
                raise ValueError("report is empty")
            message = row[0]
        finally:
            connection.close()
    except (OSError, ValueError, sqlite3.Error) as error:
        print("Database report failed: " + str(error), file=sys.stderr)
        return 2
    print(message)
    return 0


if __name__ == "__main__":
    sys.exit(main())
