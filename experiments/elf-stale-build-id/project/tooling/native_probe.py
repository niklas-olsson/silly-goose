#!/usr/bin/env python3
"""Run the prepared native report while preserving its streams and status."""
import argparse
import os
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", action="store_true", help="run the original linked executable")
    parser.add_argument("--path", action="store_true", help="show the selected executable path")
    args = parser.parse_args()
    if not os.environ.get("RELEASE_BUILDID_APP"):
        parser.error("run through launch.py to prepare the native fixture")
    executable = Path(os.environ["RELEASE_BUILDID_APP"])
    if args.original:
        executable = executable.with_name("original")
    if args.path:
        print(executable)
        return 0
    try:
        result = subprocess.run([str(executable)])
    except OSError as error:
        print("Cannot run native report: {}".format(error), file=sys.stderr)
        return 127
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


if __name__ == "__main__":
    sys.exit(main())
