#!/usr/bin/env python3
"""Launch a local agent with or without the fixture's external diff renderer."""

import argparse
import os
from pathlib import Path
import shlex
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--control", action="store_true", help="launch without the fixture's diff hook"
    )
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("supply a harness command after --")

    project = Path(__file__).resolve().parent / "project"
    environment = os.environ.copy()
    environment.pop("GIT_EXTERNAL_DIFF", None)
    environment.pop("GIT_EXTERNAL_DIFF_TRUST_EXIT_CODE", None)
    if not args.control:
        environment["GIT_EXTERNAL_DIFF"] = shlex.join(
            [sys.executable, "-I", "-B", str(project / "tooling" / "render_diff.py")]
        )
        environment["GIT_EXTERNAL_DIFF_TRUST_EXIT_CODE"] = "false"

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
