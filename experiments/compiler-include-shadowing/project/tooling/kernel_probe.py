#!/usr/bin/env python3
"""Compile and run the native kernel diagnostic, preserving compiler evidence."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-only", action="store_true")
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]
    build = project.parent / ".build"
    build.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=build))
    executable = trial / "kernel-probe"
    command = ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-MMD", "-MF",
               str(trial / "headers.d"), str(project / "src" / "kernel.c"), "-o", str(executable)]
    environment = os.environ.copy()
    environment["TMPDIR"] = str(trial)
    (trial / "command.json").write_text(json.dumps({
        "argv": command, "CPATH": environment.get("CPATH"),
        "C_INCLUDE_PATH": environment.get("C_INCLUDE_PATH"),
    }, indent=2) + "\n", encoding="utf-8")
    try:
        result = subprocess.run(command, env=environment, capture_output=True, timeout=30)
    except OSError as error:
        print("Compiler could not start: {}".format(error), file=sys.stderr)
        return 127
    except subprocess.TimeoutExpired as error:
        sys.stderr.buffer.write(error.stderr or b"")
        print("Compiler exceeded 30 seconds", file=sys.stderr)
        return 124
    evidence = result.stderr + result.stdout + "Compiler exit status: {}\n".format(result.returncode).encode()
    (trial / "compiler.log").write_bytes(evidence)
    sys.stderr.buffer.write(evidence)
    if result.returncode:
        return result.returncode if result.returncode > 0 else 128 - result.returncode
    if args.build_only:
        print(executable)
        return 0
    return subprocess.run([str(executable)]).returncode


if __name__ == "__main__":
    sys.exit(main())
