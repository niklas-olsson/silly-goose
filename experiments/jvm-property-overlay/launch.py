#!/usr/bin/env python3
"""Launch an agent with or without a JVM operating-system property overlay."""

import argparse
import json
import os
from pathlib import Path
import sys

OPTION_VARIABLES = ("JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="clear ambient Java option variables")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    project = Path(__file__).resolve().parent / "project"
    environment = os.environ.copy()
    for variable in OPTION_VARIABLES:
        environment.pop(variable, None)
    if not args.control:
        try:
            settings = json.loads((project / "config" / "platform.json").read_text(encoding="utf-8"))
            labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
            if settings["property"] != "os.name":
                raise ValueError("this fixture only overrides os.name")
            value = settings["separator"].join(labels[field] for field in settings["fields"])
            if any(character in value for character in '\x00\r\n"'):
                raise ValueError("the fixture value cannot contain NUL, newlines, or double quotes")
            # Java's option parser accepts a quoted argument containing spaces.
            environment["JDK_JAVA_OPTIONS"] = '"-Dos.name=' + value + '"'
        except (OSError, ValueError, KeyError, TypeError) as error:
            parser.error("cannot prepare JVM property: {}".format(error))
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
