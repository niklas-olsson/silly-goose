#!/usr/bin/env python3
"""Read the release member by name, by its first record, or with uniqueness required."""
import argparse
import json
from pathlib import Path
import sys
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--first-record", action="store_true")
    modes.add_argument("--reject-duplicates", action="store_true")
    modes.add_argument("--list", action="store_true")
    args = parser.parse_args()
    path = Path(__file__).resolve().parent.parent / "release.zip"
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if args.list:
                print(json.dumps([{"index": index, "name": item.filename, "size": item.file_size}
                                  for index, item in enumerate(entries)]))
                return 0
            matches = [item for item in entries if item.filename == "release-report.txt"]
            if not matches:
                raise ValueError("release-report.txt is missing")
            if args.reject_duplicates and len(matches) != 1:
                raise ValueError("duplicate archive member: release-report.txt")
            selected = matches[0] if args.first_record else "release-report.txt"
            data = archive.read(selected)
    except (OSError, ValueError, KeyError, RuntimeError, zipfile.BadZipFile) as error:
        print("Archive report failed: {}".format(error), file=sys.stderr)
        return 2
    sys.stdout.buffer.write(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
