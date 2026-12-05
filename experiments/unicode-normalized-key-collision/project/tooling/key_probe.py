#!/usr/bin/env python3
"""Index release records with an explicitly selected Unicode normalization."""
import argparse
import json
import os
from pathlib import Path
import sys
import unicodedata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true", help="use exact source keys")
    parser.add_argument("--reject-collisions", action="store_true")
    parser.add_argument("--evidence", action="store_true", help="report source and indexed keys")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    form = os.environ.get("RELEASE_KEY_NORMALIZATION", "NFKC")
    try:
        if form not in ("NFKC", "NFC"):
            raise ValueError("unsupported normalization form")
        rows = json.loads((root / "config/records.json").read_text(encoding="utf-8"))
        labels = json.loads((root / "resources/labels.json").read_text(encoding="utf-8"))
        index = {}
        evidence = []
        for row in rows:
            key = row["key"] if args.raw else unicodedata.normalize(form, row["key"]).casefold()
            if key in index and args.reject_collisions:
                raise ValueError("normalized key collision: " + key)
            index[key] = row["fields"]
            evidence.append({"source": row["key"], "indexed": key})
        value = " ".join(labels[field] for field in index["report"])
        if args.evidence:
            print(json.dumps({"form": form, "unicode_version": unicodedata.unidata_version,
                              "rows": evidence, "value": value}, ensure_ascii=True))
        else:
            print(value)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print("Key lookup failed: {}".format(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
