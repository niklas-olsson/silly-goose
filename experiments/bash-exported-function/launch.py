#!/usr/bin/env python3
"""Launch an agent with or without a function imported by child Bash shells."""

import argparse
import os
from pathlib import Path
import shlex
import sys


FUNCTION_KEY = "BASH_FUNC_uname%%"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")

    project = Path(__file__).resolve().parent / "project"
    environment = os.environ.copy()
    environment.pop(FUNCTION_KEY, None)
    if not args.control:
        renderer = shlex.join([
            sys.executable, "-I", "-B", str(project / "tooling" / "kernel-label.py")
        ])
        environment[FUNCTION_KEY] = (
            '() { if [ "$#" -eq 1 ] && [ "$1" = "-s" ]; then '
            + renderer + '; else command uname "$@"; fi; }'
        )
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
