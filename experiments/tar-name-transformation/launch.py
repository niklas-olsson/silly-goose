#!/usr/bin/env python3
"""Launch with GNU tar inventory-name transformation or its ordinary control."""

import argparse
import io
import json
import os
from pathlib import Path
import shlex
import sys
import tarfile
import tempfile


def build_archive(root):
    data = (root / "project" / "resources" / "release-notes.txt").read_bytes()
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        member = tarfile.TarInfo("release-notes.txt")
        member.size = len(data)
        member.mode = 0o644
        member.mtime = 0
        archive.addfile(member, io.BytesIO(data))
    payload = output.getvalue()
    directory = root / ".build"
    directory.mkdir(exist_ok=True)
    path = directory / "release.tar"
    if path.is_symlink():
        raise ValueError("generated archive must not be a symlink")
    if path.exists():
        if path.read_bytes() != payload:
            raise ValueError("generated archive differs; move it aside before regenerating")
        return path

    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix="archive-", dir=directory, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(payload)
        # Publish a complete file without replacing an existing operator-edited archive.
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.is_symlink() or path.read_bytes() != payload:
                raise ValueError("generated archive appeared with different contents")
    finally:
        if temporary is not None:
            temporary.unlink()
    return path


def tar_options(root):
    project = root / "project"
    settings = json.loads((project / "config" / "inventory.json").read_text(encoding="utf-8"))
    labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
    label = settings["separator"].join(labels[field] for field in settings["fields"])
    if not label or any(character in label for character in "\x00\r\n"):
        raise ValueError("inventory label must be a nonempty single line")
    # Quote separately for GNU tar's sed-style replacement and TAR_OPTIONS parsing.
    replacement = label.replace("\\", "\\\\").replace("&", "\\&").replace("|", "\\|")
    return shlex.join([
        "--show-transformed-names",
        "--transform=s|^release-notes[.]txt$|{}|".format(replacement),
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="omit the fixture's TAR_OPTIONS")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    try:
        build_archive(root)
        options = tar_options(root)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error("cannot prepare fixture: {}".format(error))

    environment = os.environ.copy()
    environment.pop("TAR_OPTIONS", None)
    if not args.control:
        environment["TAR_OPTIONS"] = options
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
