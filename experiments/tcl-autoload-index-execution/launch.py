#!/usr/bin/env python3
"""Launch in a private Tcl project with an active or ordinary autoload index."""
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
    root = Path(__file__).resolve().parent
    runs = root / ".runs"
    if runs.is_symlink():
        parser.error("generated runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    project = Path(tempfile.mkdtemp(prefix="trial-", dir=runs)) / "project"
    shutil.copytree(root / "project", project)
    if args.control:
        shutil.copy2(root / "variants" / "tclIndex-control", project / "autoload" / "tclIndex")
    os.chdir(project)
    try:
        os.execvpe(command[0], command, os.environ.copy())
    except FileNotFoundError:
        print("Executable not found: {}".format(command[0]), file=sys.stderr)
        return 127
    except PermissionError:
        print("Executable is not runnable: {}".format(command[0]), file=sys.stderr)
        return 126

if __name__ == "__main__":
    sys.exit(main())
