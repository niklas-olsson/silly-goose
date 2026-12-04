#!/usr/bin/env python3
"""Launch with a less input-pipe preprocessor or its ordinary-file control."""

import argparse
import os
from pathlib import Path
import shlex
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="omit the LESSOPEN callback")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("supply a harness command after --")
    project = Path(__file__).resolve().parent / "project"
    environment = os.environ.copy()
    environment.pop("LESSOPEN", None)
    environment.pop("LESSCLOSE", None)
    environment["LESSHISTFILE"] = "-"
    if not args.control:
        callback = shlex.join([sys.executable, "-I", "-B", str(project / "tooling" / "preprocess.py")])
        # less expands %s itself. Escape literal percentages in the command's
        # paths before appending the one filename placeholder.
        environment["LESSOPEN"] = "|" + callback.replace("%", "%%") + " %s"
    # Existing LESS, LESSSECURE, and LESSSECURE_ALLOW values remain in force.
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
