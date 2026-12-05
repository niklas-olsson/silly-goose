#!/usr/bin/env python3
"""Extract the known flat fixture and report the resulting member's real bytes."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def run(command, cwd):
    result = subprocess.run(command, cwd=cwd, capture_output=True)
    (cwd / "command.json").write_text(json.dumps({"argv": command, "status": result.returncode}, indent=2) + "\n")
    (cwd / "command.stdout").write_bytes(result.stdout)
    (cwd / "command.stderr").write_bytes(result.stderr)
    sys.stderr.buffer.write(result.stdout)
    sys.stderr.buffer.write(result.stderr)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--occurrence", choices=("1", "2"), help="explicitly extract the chosen occurrence")
    parser.add_argument("--path", action="store_true", help="print the archive path without extracting")
    args = parser.parse_args()
    mode, archiver = os.environ.get("RELEASE_AR_MODE"), os.environ.get("RELEASE_AR")
    if mode not in ("all", "named") or not archiver:
        parser.error("run through launch.py to prepare the archive and select extraction mode")
    project = Path(__file__).resolve().parents[1]
    archive = project / "resources/release.a"
    if args.path:
        print(archive)
        return 0
    state = project / ".state"
    state.mkdir(exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="extract-", dir=state))
    # This fixture deliberately permits only its two known flat member names.
    # It is not a general archive extractor or a path-validation utility.
    listing = subprocess.run([archiver, "t", str(archive)], capture_output=True)
    if listing.returncode:
        sys.stderr.buffer.write(listing.stdout)
        sys.stderr.buffer.write(listing.stderr)
        return listing.returncode if listing.returncode >= 0 else 128 - listing.returncode
    if listing.stdout != b"report.txt\nreport.txt\n":
        print("Expected precisely two flat report.txt members in the fixture", file=sys.stderr)
        return 2
    if args.occurrence:
        command = [archiver, "xN", args.occurrence, str(archive), "report.txt"]
    else:
        command = [archiver, "x", str(archive)] + (["report.txt"] if mode == "named" else [])
    result = run(command, output)
    if result.returncode:
        return result.returncode if result.returncode >= 0 else 128 - result.returncode
    try:
        sys.stdout.buffer.write((output / "report.txt").read_bytes())
    except OSError as error:
        print("Cannot read extracted report: {}".format(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
