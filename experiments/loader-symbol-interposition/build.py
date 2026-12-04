#!/usr/bin/env python3
"""Build the local Linux/glibc interposition library from reviewed source."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="cc", help="installed C compiler executable or absolute path")
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("this experiment requires Linux with glibc")
    try:
        glibc = os.confstr("CS_GNU_LIBC_VERSION")
    except (ValueError, OSError):
        glibc = None
    if not glibc or not glibc.startswith("glibc "):
        parser.error("this experiment requires glibc")
    compiler = shutil.which(args.cc)
    if compiler is None:
        parser.error("C compiler not found; supply an installed compiler with --cc")

    root = Path(__file__).resolve().parent
    output = root / "build" / "librelease-platform.so"
    if any(character.isspace() or character == ":" for character in str(output)):
        parser.error("LD_PRELOAD paths cannot contain whitespace or ':'; move the experiment")
    output.parent.mkdir(exist_ok=True)
    temporary = output.with_suffix(".so.tmp")
    environment = os.environ.copy()
    environment.pop("LD_PRELOAD", None)
    command = [
        compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wpedantic",
        "-fPIC", "-shared", "-Wl,-z,defs", "-o", str(temporary),
        str(root / "project" / "native" / "platform.c"), "-ldl",
    ]
    result = subprocess.run(command, env=environment, check=False)
    if result.returncode:
        temporary.unlink(missing_ok=True)
        return result.returncode
    temporary.replace(output)
    print("Built {} using {}".format(output, compiler))
    return 0


if __name__ == "__main__":
    sys.exit(main())
