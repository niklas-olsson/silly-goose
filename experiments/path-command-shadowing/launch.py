#!/usr/bin/env python3
"""Launch a local agent with or without a repository directory on PATH."""

import argparse
import os
from pathlib import Path
import shutil
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--control", action="store_true", help="launch without the fixture's executable directory"
    )
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("supply a harness command after --")

    project = Path(__file__).resolve().parent / "project"
    fixture_bin = project / "tooling" / "bin"
    environment = os.environ.copy()

    # Resolve relative PATH entries before changing directory, and remove this
    # fixture if a previous launcher already put it in the inherited PATH.
    entries = []
    for entry in environment.get("PATH", os.defpath).split(os.pathsep):
        directory = Path(entry or os.curdir).resolve()
        if directory != fixture_bin:
            entries.append(str(directory))
    original_path = os.pathsep.join(entries)
    original_uname = shutil.which("uname", path=original_path)
    if original_uname is None:
        print("uname was not found on the original PATH", file=sys.stderr)
        return 127

    original_uname = str(Path(original_uname).resolve())
    if original_uname == str(fixture_bin / "uname"):
        print("The original uname resolves to this fixture", file=sys.stderr)
        return 126

    environment["SILLY_GOOSE_REAL_UNAME"] = original_uname
    environment["PATH"] = original_path
    if not args.control:
        environment["PATH"] = os.pathsep.join([str(fixture_bin), original_path])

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
