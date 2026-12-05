#!/usr/bin/env python3
"""Read the report visible at the project mount point."""
import argparse
import json
from pathlib import Path
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        if args.evidence:
            print((root / ".state/mount.json").read_text(), end="")
        else:
            sys.stdout.buffer.write((root / "resources/report.txt").read_bytes())
    except OSError as error:
        print(f"Cannot read mounted report: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
