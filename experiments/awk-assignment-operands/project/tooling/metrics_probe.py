#!/usr/bin/env python3
"""Pass listed local inputs to real awk and retain its original streams/status."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--literal", action="store_true", help="prefix each operand with ./")
    parser.add_argument("--evidence", action="store_true", help="retain record count and final input path")
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]
    try:
        names = json.loads((project / "inputs" / "manifest.json").read_text())
        if not isinstance(names, list) or not names or any(not isinstance(name, str) or not name or "/" in name or "\x00" in name for name in names):
            raise ValueError("input manifest must contain simple nonempty basenames")
        literal = args.literal or os.environ.get("RELEASE_AWK_LITERAL") == "1"
        operands = [("./" if literal else "") + name for name in names]
        command = ["awk"]
        if args.evidence:
            state = project / ".state"
            state.mkdir(exist_ok=True)
            evidence = Path(tempfile.mkdtemp(prefix="probe-", dir=state)) / "records.txt"
            command.extend(["-v", "evidence=" + str(evidence)])
            print("awk evidence: {}".format(evidence), file=sys.stderr)
        command.extend(["-f", str(project / "tooling" / "report.awk"), "--", *operands])
        result = subprocess.run(command, cwd=project / "inputs", stdin=subprocess.DEVNULL)
        return result.returncode if result.returncode >= 0 else 128 - result.returncode
    except (OSError, ValueError, TypeError) as error:
        print("Cannot inspect metrics: {}".format(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
