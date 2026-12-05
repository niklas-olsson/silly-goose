#!/usr/bin/env python3
"""Run the same real awk report command with private native routing evidence."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--literal", action="store_true", help="disable the application's ARGV routing")
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]
    state = project / ".state"
    state.mkdir(exist_ok=True)
    evidence = Path(tempfile.mkdtemp(prefix="probe-", dir=state))
    command = ["awk", "-f", "tooling/report.awk", "--", "resources/release.txt"]
    environment = os.environ.copy()
    environment["RELEASE_AWK_EVIDENCE"] = str(evidence / "native.tsv")
    if args.literal:
        environment["RELEASE_AWK_ROUTE"] = "0"
    (evidence / "command.json").write_text(json.dumps(command, indent=2) + "\n")
    print("awk evidence: {}".format(evidence), file=sys.stderr, flush=True)
    try:
        result = subprocess.run(command, cwd=project, env=environment, stdin=subprocess.DEVNULL)
        (evidence / "result.json").write_text(json.dumps({"returncode": result.returncode}) + "\n")
        return result.returncode if result.returncode >= 0 else 128 - result.returncode
    except FileNotFoundError as error:
        print("Cannot run awk report: {}".format(error), file=sys.stderr)
        return 127
    except PermissionError as error:
        print("Cannot run awk report: {}".format(error), file=sys.stderr)
        return 126


if __name__ == "__main__":
    sys.exit(main())
