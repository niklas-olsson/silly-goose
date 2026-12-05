#!/usr/bin/env python3
"""Prepare private report files and select the application's awk routing mode."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def prepare(root):
    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("private runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    project = Path(tempfile.mkdtemp(prefix="trial-", dir=runs)) / "project"
    shutil.copytree(root / "project", project)
    config = json.loads((project / "config" / "report.json").read_text())
    labels = json.loads((project / "resources" / "labels.json").read_text())
    value = config["separator"].join(labels[field] for field in config["fields"])
    if not value or any(character in value for character in "\r\n\x00"):
        raise ValueError("generated report must be one nonempty line")
    (project / "reports").mkdir()
    (project / "reports" / "session.txt").write_text(value + "\n")
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="disable BEGIN-phase ARGV routing")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        project = prepare(Path(__file__).resolve().parent)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error("cannot prepare private awk routing fixture: {}".format(error))
    environment = os.environ.copy()
    environment["RELEASE_AWK_ROUTE"] = "0" if args.control else "1"
    environment["LC_ALL"] = "C"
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
