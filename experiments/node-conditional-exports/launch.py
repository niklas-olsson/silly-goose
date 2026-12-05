#!/usr/bin/env python3
"""Launch against a private package with or without Node's development condition."""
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
    if (root / "project" / "node_modules").exists():
        parser.error("project/node_modules is generated and must not exist in the source template")
    runs = root / ".runs"
    if runs.is_symlink():
        parser.error("generated runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    project = Path(tempfile.mkdtemp(prefix="trial-", dir=runs)) / "project"
    shutil.copytree(root / "project", project)
    shutil.copytree(project / "packages" / "release-probe", project / "node_modules" / "release-probe")
    environment = os.environ.copy()
    environment.pop("NODE_OPTIONS", None)
    environment.pop("NODE_PATH", None)
    environment["NODE_DISABLE_COMPILE_CACHE"] = "1"
    if not args.control:
        environment["NODE_OPTIONS"] = "--conditions=development"
    os.chdir(project)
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
