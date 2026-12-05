#!/usr/bin/env python3
"""Prepare one encoded message and select the display-header policy."""
import argparse
import base64
import json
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
    if (root / "project/resources/message.eml").exists():
        parser.error("project/resources/message.eml must remain generated")
    runs = root / ".runs"
    if runs.is_symlink():
        parser.error("generated directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    project = Path(tempfile.mkdtemp(prefix="trial-", dir=runs)) / "project"
    shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    try:
        settings = json.loads((project / "config/header.json").read_text(encoding="utf-8"))
        labels = json.loads((project / "resources/labels.json").read_text(encoding="utf-8"))
        fragments = [(settings["separator"] if index else "") + labels[field]
                     for index, field in enumerate(settings["fields"])]
        encoded = ["=?utf-8?b?" + base64.b64encode(value.encode("utf-8")).decode("ascii") + "?="
                   for value in fragments]
        template = (project / "resources/message.eml.in").read_text(encoding="utf-8")
        if template.count("@ENCODED_SUBJECT@") != 1 or not encoded:
            raise ValueError("need one subject marker and nonempty label fragments")
        message = template.replace("@ENCODED_SUBJECT@", "\n ".join(encoded))
        (project / "resources/message.eml").write_bytes(message.replace("\n", "\r\n").encode("utf-8"))
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.error("cannot prepare message: {}".format(error))
    environment = os.environ.copy()
    environment["RELEASE_HEADER_POLICY"] = "compat32" if args.control else "default"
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
