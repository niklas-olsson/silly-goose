#!/usr/bin/env python3
"""Link the prepared kernel probe objects, retain evidence, and run on success."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def status(code):
    return code if code >= 0 else 128 - code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--without-wrap", action="store_true", help="use the plain response file")
    parser.add_argument("--build-only", action="store_true", help="print the linked executable path")
    parser.add_argument("--machine", action="store_true", help="print the unchanged machine field")
    args = parser.parse_args()
    if not os.environ.get("RELEASE_WRAP_TRIAL"):
        parser.error("run through launch.py to prepare the native objects")
    trial = Path(os.environ["RELEASE_WRAP_TRIAL"]).resolve()
    compiler = json.loads((trial / "build.json").read_text())["compiler"]
    response = trial / ("plain.rsp" if args.without_wrap else "link.rsp")
    build = Path(tempfile.mkdtemp(prefix="probe-", dir=trial))
    executable = build / "kernel"
    command = [compiler, str(trial / "caller.o"), str(trial / "wrapper.o"),
               "@" + str(response), "-o", str(executable)]
    (build / "link-command.json").write_text(json.dumps(command, indent=2) + "\n")
    (build / "link.rsp").write_bytes(response.read_bytes())
    result = subprocess.run(command, capture_output=True)
    (build / "link.stdout").write_bytes(result.stdout)
    (build / "link.stderr").write_bytes(result.stderr)
    sys.stderr.buffer.write(result.stdout)
    sys.stderr.buffer.write(result.stderr)
    if result.returncode:
        print("Link failed with status {}".format(result.returncode), file=sys.stderr)
        return status(result.returncode)
    if args.build_only:
        print(executable)
        return 0
    result = subprocess.run([str(executable)] + (["--machine"] if args.machine else []))
    return status(result.returncode)


if __name__ == "__main__":
    sys.exit(main())
