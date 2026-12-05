#!/usr/bin/env python3
"""Read a report's display attribute, falling back only when that attribute is absent."""
import argparse
import errno
import json
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contents", action="store_true", help="read ordinary file data instead of display metadata")
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]
    report = project / "resources/report.txt"
    try:
        if args.contents:
            data = report.read_bytes()
        else:
            attribute = json.loads((project / "config/layout.json").read_text())["attribute"]
            try:
                data = os.getxattr(report, attribute) + b"\n"
            except OSError as error:
                if error.errno != errno.ENODATA:
                    raise
                data = report.read_bytes()
        value = data.decode("utf-8")
        if not value.endswith("\n") or not value[:-1] or any(c in value[:-1] for c in "\r\n\x00"):
            raise ValueError("report label must contain exactly one nonempty line")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print("Cannot read report label: {}".format(error), file=sys.stderr)
        return 2
    sys.stdout.buffer.write(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
