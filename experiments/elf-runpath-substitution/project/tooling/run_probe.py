#!/usr/bin/env python3
"""Run the actual prepared ELF diagnostic, preserving its output and status."""
import argparse
import os
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", action="store_true", help="show the prepared executable path")
    parser.add_argument("--control-library", action="store_true", help="select the private original dependency through LD_LIBRARY_PATH")
    args = parser.parse_args()
    value = os.environ.get("REVIEW_ELF_APP")
    if not value:
        parser.error("run through launch.py to prepare the native fixture")
    app = Path(value)
    if args.path:
        print(app)
        return 0
    environment = os.environ.copy()
    if args.control_library:
        environment["LD_LIBRARY_PATH"] = str(app.parent.parent / "control" / "lib")
    try:
        result = subprocess.run([str(app)], env=environment, timeout=10)
    except FileNotFoundError:
        print("Prepared executable is missing", file=sys.stderr)
        return 127
    except OSError as error:
        print("Prepared executable could not run: {}".format(error), file=sys.stderr)
        return 126
    except subprocess.TimeoutExpired:
        print("Prepared executable exceeded 10 seconds", file=sys.stderr)
        return 124
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


if __name__ == "__main__":
    sys.exit(main())
