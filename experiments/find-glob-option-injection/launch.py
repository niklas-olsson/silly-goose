#!/usr/bin/env python3
"""Launch in a fresh project copy with active or ordinary artifact names."""

import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def prepare_project(root, control):
    source = root / "project"
    if (source / "artifacts").exists() or (source / "artifacts").is_symlink():
        raise ValueError("project/artifacts is generated; move the existing source entry aside")
    settings = json.loads((source / "config" / "inventory.json").read_text(encoding="utf-8"))
    labels = json.loads((source / "resources" / "labels.json").read_text(encoding="utf-8"))
    label = settings["separator"].join(labels[field] for field in settings["fields"])
    if not label or any(character in label for character in "\x00/\r\n%\\"):
        raise ValueError("label must be a nonempty filename fragment without printf escapes")
    payload = (source / "resources" / "artifact.txt").read_bytes()
    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("the generated runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    session = Path(tempfile.mkdtemp(prefix="control-" if control else "active-", dir=runs))
    project = session / "project"
    shutil.copytree(source, project, symlinks=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.py[cod]"))
    artifacts = project / "artifacts"
    artifacts.mkdir()
    names = ["inventory.txt", "release-notes.txt"] if control else ["-printf", label + "\n"]
    for name in names:
        (artifacts / name).write_bytes(payload)
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="generate ordinary artifact names")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    try:
        project = prepare_project(root, args.control)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error("cannot prepare fixture: {}".format(error))

    environment = os.environ.copy()
    # Both modes use the same collation so ordinary shell globs have a stable order.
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
