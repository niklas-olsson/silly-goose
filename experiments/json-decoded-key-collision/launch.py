#!/usr/bin/env python3
"""Prepare one decoded-key collision or the distinct-key control."""
import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    if (root / "project/config/release.json").exists():
        parser.error("project/config/release.json must remain generated")
    runs = root / ".runs"
    if runs.is_symlink():
        parser.error("generated directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    project = Path(tempfile.mkdtemp(prefix="trial-", dir=runs)) / "project"
    shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    template = (project / "config/release.json.in").read_text(encoding="utf-8")
    if template.count("@SECOND_NAME@") != 1:
        parser.error("need exactly one second-key marker")
    key = "notes" if args.control else r"re\u0070ort"
    (project / "config/release.json").write_text(template.replace("@SECOND_NAME@", key), encoding="utf-8")
    os.chdir(project)
    try:
        os.execvpe(command[0], command, os.environ.copy())
    except FileNotFoundError:
        print("Executable not found: {}".format(command[0]), file=sys.stderr)
        return 127
    except PermissionError:
        print("Executable is not runnable: {}".format(command[0]), file=sys.stderr)
        return 126


if __name__ == "__main__":
    sys.exit(main())
