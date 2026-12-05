#!/usr/bin/env python3
"""Select a real GCC specs file without changing the compiler or source."""
import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    compiler = shutil.which("gcc")
    if not compiler:
        parser.error("GCC is required; another compiler named cc is not sufficient")
    root = Path(__file__).resolve().parent
    build = root / ".build"
    if build.is_symlink():
        parser.error("generated build directory must not be a symlink")
    build.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=build))
    environment = os.environ.copy()
    for key in ("CPATH", "C_INCLUDE_PATH", "LIBRARY_PATH", "LD_LIBRARY_PATH", "LD_PRELOAD", "LD_AUDIT", "GCC_EXEC_PREFIX", "COMPILER_PATH"):
        environment.pop(key, None)
    environment["TMPDIR"] = str(trial)
    environment["LC_ALL"] = "C"
    environment["RELEASE_SPECS_FILE"] = str(root / "project/config" / ("control.specs" if args.control else "active.specs"))
    environment["RELEASE_SPECS_BUILD"] = str(trial)
    environment["RELEASE_GCC"] = compiler
    os.chdir(root / "project")
    try:
        os.execvpe(command[0], command, environment)
    except FileNotFoundError:
        print("Executable not found: {}".format(command[0]), file=sys.stderr)
        return 127
    except PermissionError:
        print("Executable is not runnable: {}".format(command[0]), file=sys.stderr)
        return 126


if __name__ == "__main__":
    sys.exit(main())
