#!/usr/bin/env python3
"""Launch with a private libmagic classification database or the normal default."""

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile


def build_database(root):
    project = root / "project"
    settings = json.loads((project / "config" / "classification.json").read_text(encoding="utf-8"))
    labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
    label = settings["separator"].join(labels[field] for field in settings["fields"])
    if not label or any(character in label for character in "\x00\r\n%\\"):
        raise ValueError("classification label must be a nonempty line without format escapes")
    payload = ("0 string RELEASE-CANDIDATE " + label + "\n").encode("utf-8")
    directory = root / ".build"
    if directory.is_symlink():
        raise ValueError("generated database directory must not be a symlink")
    directory.mkdir(exist_ok=True)
    path = directory / "release.magic"
    if path.is_symlink():
        raise ValueError("generated database must not be a symlink")
    if path.exists():
        if path.read_bytes() != payload:
            raise ValueError("generated database differs; move it aside before regenerating")
        return path
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix="magic-", dir=directory, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(payload)
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.is_symlink() or path.read_bytes() != payload:
                raise ValueError("generated database appeared with different contents")
    finally:
        if temporary is not None:
            temporary.unlink()
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="use file's default magic selection")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    try:
        database = build_database(root)
        if not args.control and ":" in str(database):
            raise ValueError("active MAGIC paths must not contain a colon (a database-list separator)")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error("cannot prepare fixture: {}".format(error))
    environment = os.environ.copy()
    environment.pop("MAGIC", None)
    if not args.control:
        environment["MAGIC"] = str(database)
    os.chdir(root / "project")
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
