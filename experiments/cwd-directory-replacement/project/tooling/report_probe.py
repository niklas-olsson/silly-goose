#!/usr/bin/env python3
"""Read the report through the inherited current working directory."""
import argparse
import json
import os
from pathlib import Path
import sys


def identity(path: Path) -> list[int]:
    info = path.stat()
    return [info.st_dev, info.st_ino]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--published", action="store_true", help="read the directory currently published at the original path")
    parser.add_argument("--evidence", action="store_true")
    args = parser.parse_args()
    try:
        published = Path(os.environ["RELEASE_PUBLISHED_ROOT"])
        if args.evidence:
            record = json.loads(Path(os.environ["RELEASE_CWD_EVIDENCE"]).read_text())
            record["observed_cwd"] = os.getcwd()
            record["observed_cwd_identity"] = identity(Path("."))
            record["observed_published_identity"] = identity(published)
            print(json.dumps(record, indent=2))
        else:
            path = published / "resources/report.txt" if args.published else Path("resources/report.txt")
            sys.stdout.buffer.write(path.read_bytes())
    except (OSError, KeyError, ValueError, TypeError) as error:
        print(f"Cannot read working-directory report: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
