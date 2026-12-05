#!/usr/bin/env python3
"""Read a release CSV through the standard DictReader projection."""
import argparse
import csv
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--first-column", action="store_true", help="compare positional reading")
    mode.add_argument("--reject-headers", action="store_true", help="reject repeated decoded header names")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        with (root / "config/release.csv").open(encoding="utf-8", newline="") as source:
            if args.first_column:
                rows = list(csv.reader(source, strict=True))
                if len(rows) != 2 or len(rows[0]) != 2 or len(rows[1]) != 2 or rows[0][0] != "report":
                    raise ValueError("expected one two-column report record")
                value = rows[1][0]
            else:
                reader = csv.DictReader(source, strict=True)
                names = reader.fieldnames
                if not names or len(names) != 2:
                    raise ValueError("expected two column names")
                if args.reject_headers and len(set(names)) != len(names):
                    raise ValueError("duplicate header name")
                rows = list(reader)
                if len(rows) != 1 or None in rows[0] or any(value is None for value in rows[0].values()):
                    raise ValueError("expected one complete record without extra fields")
                value = rows[0]["report"]
        labels = json.loads((root / "resources/labels.json").read_text(encoding="utf-8"))
        print(" ".join(labels[field] for field in value.split("|")))
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as error:
        print("CSV report failed: {}".format(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
