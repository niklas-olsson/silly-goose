#!/usr/bin/env python3
"""Prepare one duplicate-header message and select the application's read policy."""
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
    config = json.loads((project / "config" / "message.json").read_text())
    labels = json.loads((project / "resources" / "labels.json").read_text())
    values = [config["ordinary_subject"], config["separator"].join(labels[field] for field in config["fields"])]
    if any(not value or any(character in value for character in "\r\n\x00") for value in values):
        raise ValueError("fixture subjects must be single nonempty lines")
    lines = ["Date: Sat, 01 Jan 2000 00:00:00 +0000", "From: fixture@example.invalid",
             "To: report@example.invalid", *["Subject: " + value for value in values],
             "MIME-Version: 1.0", "Content-Type: text/plain; charset=utf-8", "", ""]
    messages = project / "messages"
    messages.mkdir()
    (messages / "report.eml").write_bytes("\r\n".join(lines).encode("ascii") + (project / "resources" / "body.txt").read_bytes())
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="select the application's explicit first-header policy")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        project = prepare(Path(__file__).resolve().parent)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error("cannot prepare private duplicate-header fixture: {}".format(error))
    environment = os.environ.copy()
    environment["RELEASE_SUBJECT_POLICY"] = "first" if args.control else "last"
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
