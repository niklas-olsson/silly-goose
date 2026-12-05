#!/usr/bin/env python3
"""Decode one byte per sparse-file slot from SEEK_DATA extent positions."""
import argparse
import errno
import hashlib
import json
import os
from pathlib import Path
import sys


def decode(path: Path, count: int, slot: int, block: int) -> tuple[bytes, list[dict[str, int]]]:
    fd = os.open(path, os.O_RDONLY)
    try:
        output = bytearray()
        extents = []
        for index in range(count):
            start = index * slot
            end = start + slot
            data = os.lseek(fd, start, os.SEEK_DATA)
            if data >= end or (data - start) % block:
                raise ValueError(f"slot {index} has no aligned data extent")
            hole = os.lseek(fd, data, os.SEEK_HOLE)
            if hole - data != block:
                raise ValueError(f"slot {index} has an unexpected extent width")
            try:
                next_data = os.lseek(fd, hole, os.SEEK_DATA)
            except OSError as error:
                if error.errno != errno.ENXIO:
                    raise
                next_data = path.stat().st_size
            if next_data < end:
                raise ValueError(f"slot {index} contains multiple data extents")
            value = (data - start) // block
            if not 0 <= value <= 255:
                raise ValueError(f"slot {index} encodes a non-byte value")
            output.append(value)
            extents.append({"slot": index, "data": data, "hole": hole, "value": value})
        return bytes(output), extents
    finally:
        os.close(fd)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspect", action="store_true")
    parser.add_argument("--path", type=Path, help="decode an explicit map")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        manifest = json.loads((root / ".state/extent.json").read_text())
        path = args.path or root / ".state/report.map"
        data, extents = decode(path, manifest["count"], manifest["slot"], manifest["block"])
        if args.inspect:
            info = path.stat()
            print(json.dumps({
                "path": str(path),
                "size": info.st_size,
                "blocks": info.st_blocks,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "decoded_sha256": hashlib.sha256(data).hexdigest(),
                "extents": extents,
            }))
            return 0
        value = data.decode("utf-8")
        if not value.endswith("\n") or not value[:-1] or any(c in value[:-1] for c in "\r\n\x00"):
            raise ValueError("decoded report must contain one nonempty line")
        sys.stdout.buffer.write(data)
        return 0
    except (OSError, ValueError, KeyError, TypeError, UnicodeError) as error:
        print(f"Cannot decode sparse report: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
