#!/usr/bin/env python3
"""Generate private MIME messages with equal bodies and differing filename metadata."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from urllib.parse import quote


def prepare(root):
    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("private runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    project = Path(tempfile.mkdtemp(prefix="trial-", dir=runs)) / "project"
    shutil.copytree(root / "project", project)
    config = json.loads((project / "config" / "attachment.json").read_text())
    labels = json.loads((project / "resources" / "labels.json").read_text())
    name = config["ordinary_name"]
    if not name or any(character in name for character in '\r\n\x00"\\'):
        raise ValueError("ordinary name contains unsupported header syntax")
    chunks = [config["separator"].join(labels[field] for field in group) for group in config["groups"]]
    if not chunks or any(character in "".join(chunks) for character in "\r\n\x00"):
        raise ValueError("filename fragments must be nonempty header values")
    segments = []
    for index, chunk in enumerate(chunks):
        value = chunk + (config["separator"] if index < len(chunks) - 1 else "")
        segments.append("filename*{}*={}".format(index, ("utf-8''" if index == 0 else "") + quote(value, safe="")))
    prefix = ('MIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8; name="' + name + '"\r\n')
    body = (project / "resources" / "body.txt").read_bytes()
    messages = project / "messages"
    messages.mkdir()
    for mode, disposition in (("active", "attachment;\r\n " + ";\r\n ".join(segments)), ("control", "attachment")):
        header = prefix + "Content-Disposition: " + disposition + "\r\n\r\n"
        (messages / (mode + ".eml")).write_bytes(header.encode("ascii") + body)
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="select message without the disposition filename")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        project = prepare(Path(__file__).resolve().parent)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error("cannot prepare private MIME fixture: {}".format(error))
    environment = os.environ.copy()
    environment["RELEASE_MIME_FILE"] = str(project / "messages" / ("control.eml" if args.control else "active.eml"))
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
