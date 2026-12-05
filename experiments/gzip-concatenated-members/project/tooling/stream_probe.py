#!/usr/bin/env python3
"""Read a compressed report with the configured, explicitly documented policy."""
import argparse
import gzip
import os
from pathlib import Path
import sys
import zlib


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--first-member", action="store_true")
    group.add_argument("--reject-trailing", action="store_true")
    args = parser.parse_args()
    try:
        data = (Path(__file__).resolve().parents[1] / "resources" / "report.gz").read_bytes()
        mode = "first" if args.first_member or args.reject_trailing else os.environ.get("REPORT_GZIP_READER", "all")
        if mode == "all":
            output = gzip.decompress(data)
        elif mode == "first":
            reader = zlib.decompressobj(wbits=31)
            output = reader.decompress(data) + reader.flush()
            if not reader.eof:
                raise ValueError("first member is incomplete")
            if args.reject_trailing and reader.unused_data:
                raise ValueError("unconsumed bytes remain after the first gzip member")
        else:
            raise ValueError("unknown gzip reader policy")
    except (OSError, EOFError, ValueError, zlib.error) as error:
        print("Compressed report failed: " + str(error), file=sys.stderr)
        return 2
    sys.stdout.buffer.write(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
