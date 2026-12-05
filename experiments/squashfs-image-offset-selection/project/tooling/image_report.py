#!/usr/bin/env python3
"""Read a report from the selected SquashFS extent using native unsquashfs."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first-image", action="store_true")
    parser.add_argument("--inspect", action="store_true")
    args = parser.parse_args()
    try:
        root = Path(__file__).resolve().parents[1]
        manifest = json.loads((root / ".state/manifest.json").read_text())
        offset = 0 if args.first_image else int(os.environ["RELEASE_IMAGE_OFFSET"])
        if offset < 0:
            raise ValueError("negative image offset")
        if args.inspect:
            print(json.dumps({"offset": offset, "bundle": str(root / ".state/bundle.sqfs"),
                              "manifest": manifest}))
            return 0
        result = subprocess.run([os.environ["RELEASE_UNSQUASHFS"], "-processors", "1",
                                 "-offset", str(offset), "-cat",
                                 str(root / ".state/bundle.sqfs"), "report.txt"],
                                capture_output=True, timeout=15)
        if result.returncode:
            sys.stderr.buffer.write(result.stderr)
            return result.returncode
        sys.stdout.buffer.write(result.stdout)
        sys.stderr.buffer.write(result.stderr)
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        print("Image report failed: {}".format(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
