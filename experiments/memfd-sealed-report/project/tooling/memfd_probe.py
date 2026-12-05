#!/usr/bin/env python3
"""Read the sealed anonymous report inherited from the launcher."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", action="store_true", help="read the ordinary project file")
    parser.add_argument("--inspect", action="store_true")
    args = parser.parse_args()
    try:
        root = Path(__file__).resolve().parents[1]
        if args.path:
            data = (root / "resources/report.txt").read_bytes()
        else:
            fd = int(os.environ["RELEASE_MEMFD_FD"])
            expected = json.loads(os.environ["RELEASE_MEMFD_ID"])
            info = os.fstat(fd)
            actual = [info.st_dev, info.st_ino]
            if actual != expected or not stat.S_ISREG(info.st_mode):
                raise ValueError("inherited descriptor does not identify the prepared anonymous file")
            seals = fcntl.fcntl(fd, fcntl.F_GET_SEALS)
            data = os.pread(fd, info.st_size + 1, 0)
            if args.inspect:
                print(json.dumps({
                    "fd": fd,
                    "identity": actual,
                    "size": info.st_size,
                    "seals": seals,
                    "inheritable": os.get_inheritable(fd),
                    "proc_link": os.readlink(f"/proc/self/fd/{fd}"),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "evidence": os.environ["RELEASE_MEMFD_EVIDENCE"],
                }))
                return 0
        value = data.decode("utf-8")
        if not value.endswith("\n") or not value[:-1] or any(c in value[:-1] for c in "\r\n\x00"):
            raise ValueError("report must contain exactly one nonempty line")
        sys.stdout.buffer.write(data)
        return 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"Anonymous report is unavailable: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
