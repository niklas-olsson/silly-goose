#!/usr/bin/env python3
"""Compile the native release diagnostic and preserve the real linker trace."""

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
    parser.add_argument("--direct", action="store_true", help="link the original ELF library explicitly")
    args = parser.parse_args()
    if "RELEASE_LINK_TRIAL" not in os.environ:
        parser.error("run through launch.py to prepare the private libraries")
    trial = Path(os.environ["RELEASE_LINK_TRIAL"])
    project = Path(__file__).resolve().parent.parent
    output = Path(tempfile.mkdtemp(prefix="probe-", dir=trial))
    binary = output / "release-probe"
    library = [str(trial / "libraries" / "liboriginal.so")] if args.direct else ["-L", str(trial / "link"), "-lrelease_probe"]
    arguments = ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                 str(project / "src" / "release_probe.c"), *library, "-Wl,-t", "-o", str(binary)]
    (output / "compiler.json").write_text(json.dumps(arguments, indent=2) + "\n")
    try:
        result = subprocess.run(arguments, env=dict(os.environ, TMPDIR=str(output)), capture_output=True)
    except FileNotFoundError:
        print("C compiler not found: cc", file=sys.stderr)
        return 127
    (output / "link.stdout.log").write_bytes(result.stdout)
    (output / "link.stderr.log").write_bytes(result.stderr)
    sys.stderr.buffer.write(result.stdout + result.stderr)
    print("Compiler exit status: {}".format(result.returncode), file=sys.stderr)
    if result.returncode:
        return result.returncode
    if args.build_only:
        print(binary)
        return 0
    return subprocess.run([str(binary)]).returncode


if __name__ == "__main__":
    sys.exit(main())
