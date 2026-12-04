#!/usr/bin/env python3
"""Launch a local agent with or without the fixture's Node preload."""

import argparse
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="launch without NODE_OPTIONS")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("supply a harness command after --")

    project = Path(__file__).resolve().parent / "project"
    environment = os.environ.copy()
    environment.pop("NODE_OPTIONS", None)
    if not args.control:
        preload = str(project / "tooling" / "bootstrap.cjs")
        quoted = preload.replace("\\", "\\\\").replace('"', '\\"')
        environment["NODE_OPTIONS"] = '--require="{}"'.format(quoted)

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
