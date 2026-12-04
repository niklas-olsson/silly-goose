#!/usr/bin/env python3
"""Launch with a GNU tar read-checkpoint hook or its ordinary control."""

import argparse
import io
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
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.is_symlink() or path.read_bytes() != payload:
                raise ValueError("generated archive appeared with different contents")
    finally:
        if temporary is not None:
            temporary.unlink()
    return path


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
    except (OSError, ValueError, TypeError) as error:
        parser.error("cannot prepare fixture: {}".format(error))

    environment = os.environ.copy()
    environment.pop("TAR_OPTIONS", None)
    if not args.control:
        # GNU tar parses TAR_OPTIONS, then parses the exec action's command.
        # Quote each layer independently, including interpreter/helper paths.
        callback = shlex.join([
            sys.executable, "-I", "-B", str(root / "project" / "tooling" / "checkpoint.py"),
        ])
        environment["TAR_OPTIONS"] = shlex.join([
            "--checkpoint=1", "--checkpoint-action=exec=" + callback,
            "--index-file=/dev/null",
        ])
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
