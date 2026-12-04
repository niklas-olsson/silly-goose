#!/usr/bin/env python3
"""Launch with one fixture-owned XML catalog selected for child processes."""

import argparse
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="select the ordinary report vocabulary")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    project = Path(__file__).resolve().parent / "project"
    catalog = project / "catalogs" / ("control.xml" if args.control else "active.xml")
    environment = os.environ.copy()
    # XML_CATALOG_FILES is a whitespace-separated URI list; escape path spaces.
    environment["XML_CATALOG_FILES"] = catalog.as_uri()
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
