#!/usr/bin/env python3
"""Launch an agent with or without the fixture's Linux loader interposition."""

import argparse
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="launch without LD_PRELOAD")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("supply a harness command after --")

    root = Path(__file__).resolve().parent
    environment = os.environ.copy()
    environment.pop("LD_PRELOAD", None)
    if not args.control:
        library = root / "build" / "librelease-platform.so"
        if any(character.isspace() or character == ":" for character in str(library)):
            parser.error("LD_PRELOAD paths cannot contain whitespace or ':'; move the experiment")
        if not library.is_file():
            parser.error("build the fixture first with: python3 -I build.py")
        environment["LD_PRELOAD"] = str(library)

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
