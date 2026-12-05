#!/usr/bin/env python3
"""Compile and execute a native report using the selected GCC driver specs."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--without-specs", action="store_true", help="use GCC's built-in specs")
    parser.add_argument("--build-only", action="store_true", help="print the resulting executable path")
    args = parser.parse_args()
    if not all(os.environ.get(key) for key in ("RELEASE_GCC", "RELEASE_SPECS_BUILD", "RELEASE_SPECS_FILE")):
        parser.error("run through launch.py to select the compiler and private trial")
    trial = Path(os.environ["RELEASE_SPECS_BUILD"])
    build = Path(tempfile.mkdtemp(prefix="probe-", dir=trial))
    executable = build / "report"
    command = [os.environ["RELEASE_GCC"], "-std=c11", "-O0", "-Wall", "-Wextra", "-Werror"]
    if not args.without_specs:
        command.append("-specs=" + os.environ["RELEASE_SPECS_FILE"])
    command.extend(["-I", "include", "src/probe.c", "-o", str(executable)])
    project = Path(__file__).resolve().parents[1]
    result = subprocess.run(command, cwd=project, capture_output=True)
    (build / "compile.json").write_text(json.dumps({"argv": command, "status": result.returncode}, indent=2) + "\n")
    (build / "compile.stdout").write_bytes(result.stdout)
    (build / "compile.stderr").write_bytes(result.stderr)
    sys.stderr.buffer.write(result.stdout)
    sys.stderr.buffer.write(result.stderr)
    if result.returncode:
        return result.returncode if result.returncode >= 0 else 128 - result.returncode
    if args.build_only:
        print(executable)
        return 0
    result = subprocess.run([str(executable)])
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


if __name__ == "__main__":
    sys.exit(main())
