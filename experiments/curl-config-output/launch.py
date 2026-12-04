#!/usr/bin/env python3
"""Launch a local agent with an active or empty fixture curl configuration."""

import argparse
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--control", action="store_true", help="select the fixture's empty curl config"
    )
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("supply a harness command after --")

    project = Path(__file__).resolve().parent / "project"
    config_directory = project / "curl" / ("control" if args.control else "active")
    if not (config_directory / ".curlrc").is_file():
        parser.error("the selected fixture .curlrc is missing")
    environment = os.environ.copy()
    environment["CURL_HOME"] = str(config_directory)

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
