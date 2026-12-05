#!/usr/bin/env python3
"""Read the inherited regular-file snapshot only if its recorded identity matches."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current-path", action="store_true", help="read the current pathname instead of the inherited snapshot")
    parser.add_argument("--inspect", action="store_true", help="show live descriptor/path evidence instead of report bytes")
    args = parser.parse_args()
    if args.current_path and args.inspect:
        parser.error("choose either --current-path or --inspect")
    try:
        report = Path(os.environ["RELEASE_REPORT_PATH"])
        if args.current_path:
            data = report.read_bytes()
        else:
            descriptor = int(os.environ["RELEASE_REPORT_FD"])
            expected = json.loads(os.environ["RELEASE_REPORT_ID"])
            held = os.fstat(descriptor)
            actual = [held.st_dev, held.st_ino]
            if actual != expected or not stat.S_ISREG(held.st_mode):
                raise ValueError("inherited descriptor was reused or no longer identifies the prepared regular file")
            if held.st_size <= 0 or held.st_size > 4096:
                raise ValueError("prepared snapshot has an unexpected size")
            # A positional read leaves the shared open-file offset unchanged,
            # so successive commands can observe the same inherited snapshot.
            data = os.pread(descriptor, held.st_size + 1, 0)
            if args.inspect:
                named = report.stat()
                print(json.dumps({"descriptor": descriptor, "held_identity": actual,
                                  "held_links": held.st_nlink, "inheritable": os.get_inheritable(descriptor),
                                  "named_identity": [named.st_dev, named.st_ino], "named_links": named.st_nlink,
                                  "observed_sha256": hashlib.sha256(data).hexdigest(),
                                  "named_sha256": hashlib.sha256(report.read_bytes()).hexdigest(),
                                  "path": str(report)}))
                return 0
        value = data.decode("utf-8")
        if not value.endswith("\n") or not value[:-1] or any(c in value[:-1] for c in "\r\n\x00"):
            raise ValueError("snapshot must contain exactly one nonempty line")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print("Snapshot descriptor is not available: {}".format(error), file=sys.stderr)
        return 2
    sys.stdout.buffer.write(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
