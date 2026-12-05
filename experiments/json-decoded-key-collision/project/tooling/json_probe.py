#!/usr/bin/env python3
"""Read the report field with the real JSON decoder."""
import argparse
import json
from pathlib import Path
import sys


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate decoded key: " + key)
        result[key] = value
    return result


def first_pairs(pairs):
    result = {}
    for key, value in pairs:
        result.setdefault(key, value)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--reject-duplicates", action="store_true")
    mode.add_argument("--first", action="store_true", help="compare an explicitly first-value projection")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        content = (root / "config/release.json").read_text(encoding="utf-8")
        hook = unique_pairs if args.reject_duplicates else first_pairs if args.first else None
        report = json.loads(content, object_pairs_hook=hook)
        labels = json.loads((root / "resources/labels.json").read_text(encoding="utf-8"))
        fields = report["report"]
        if not isinstance(fields, list) or not fields or not all(isinstance(item, str) for item in fields):
            raise ValueError("report must be a nonempty string list")
        print(" ".join(labels[field] for field in fields))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print("JSON report failed: {}".format(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
