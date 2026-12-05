#!/usr/bin/env python3
"""Launch with the active or ordinary Ninja response-file rule."""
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
    ninja = shutil.which("ninja")
    if not ninja:
        parser.error("Ninja is required")
    root = Path(__file__).resolve().parent
    runs = root / ".runs"
    if runs.is_symlink():
        parser.error("generated directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    project = Path(tempfile.mkdtemp(prefix="trial-", dir=runs)) / "project"
    shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    environment = os.environ.copy()
    environment["RELEASE_NINJA"] = ninja
    environment["RELEASE_NINJA_RULE"] = "report_control" if args.control else "report_active"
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
