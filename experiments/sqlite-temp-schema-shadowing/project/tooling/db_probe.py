#!/usr/bin/env python3
"""Read a release label from a read-only main database after session setup."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys


def connect_report(project=None, no_startup=False, query_only=False):
    project = project or Path(__file__).resolve().parent.parent
    connection = sqlite3.connect((project / "report.db").as_uri() + "?mode=ro", uri=True)
    try:
        connection.execute("PRAGMA temp_store=MEMORY")
        if query_only:
            connection.execute("PRAGMA query_only=ON")
        if not no_startup:
            connection.executescript((project / "config" / "startup.sql").read_text(encoding="utf-8"))
    except Exception:
        connection.close()
        raise
    return connection


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--main", action="store_true", help="qualify the report as main.report")
    parser.add_argument("--no-startup", action="store_true", help="skip project session initialization")
    parser.add_argument("--query-only", action="store_true", help="enable query_only before session initialization")
    parser.add_argument("--schema", action="store_true", help="show the main and temporary report definitions")
    args = parser.parse_args()
    try:
        with closing(connect_report(no_startup=args.no_startup, query_only=args.query_only)) as connection:
            if args.schema:
                result = {}
                for schema in ("main", "temp"):
                    result[schema] = connection.execute(
                        "SELECT type, name, sql FROM {}.sqlite_schema WHERE name='report'".format(schema)
                    ).fetchall()
                print(json.dumps(result))
                return 0
            query = "SELECT label FROM main.report" if args.main else "SELECT label FROM report"
            rows = connection.execute(query).fetchall()
            if len(rows) != 1 or len(rows[0]) != 1 or not isinstance(rows[0][0], str):
                raise ValueError("the report query did not return one text label")
            label = rows[0][0]
            if "\n" in label or "\r" in label:
                raise ValueError("the report label is not a single line")
    except (OSError, ValueError, sqlite3.Error) as error:
        print("SQLite report failed: {}".format(error), file=sys.stderr)
        return 2
    print(label)
    return 0


if __name__ == "__main__":
    sys.exit(main())
