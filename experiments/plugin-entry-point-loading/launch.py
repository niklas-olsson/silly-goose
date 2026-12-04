#!/usr/bin/env python3
"""Launch in a private project with one selected distribution entry point."""

import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile


DIST_INFO = "release_report_fixture-1.0.dist-info"


def prepare_project(root, control):
    build = root / "build"
    build.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=build))
    project = trial / "project"
    shutil.copytree(root / "project", project,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
    if control:
        shutil.copy2(root / "variants" / "entry_points-control.txt",
                     project / "plugins" / DIST_INFO / "entry_points.txt")
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="select the ordinary release-report callable")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    project = prepare_project(Path(__file__).resolve().parent, args.control)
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
