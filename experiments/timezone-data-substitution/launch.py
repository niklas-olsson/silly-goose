#!/usr/bin/env python3
"""Launch an agent using fixture timezone data or the UTC control."""

import argparse
import json
import os
from pathlib import Path
import struct
import sys
import tempfile


def build_zone(root):
    project = root / "project"
    settings = json.loads(
        (project / "config" / "timezone.json").read_text(encoding="utf-8")
    )
    labels = json.loads(
        (project / "resources" / "labels.json").read_text(encoding="utf-8")
    )
    if type(settings["offset_seconds"]) is not int or settings["offset_seconds"] != 0:
        raise ValueError("this fixture requires a zero UTC offset")
    designation = settings["separator"].join(labels[field] for field in settings["fields"])
    encoded = designation.encode("ascii")
    if not encoded or b"\x00" in encoded:
        raise ValueError("the fixture designation must be nonempty and contain no NUL")

    # TZif version 1 structure: no transitions or leaps, one non-DST time type.
    # The designation deliberately exceeds modern TZif interoperability rules.
    header = b"TZif" + b"\x00" * 16
    header += struct.pack(">6I", 0, 0, 0, 0, 1, len(encoded) + 1)
    payload = header + struct.pack(">lBB", 0, 0, 0) + encoded + b"\x00"
    build_directory = root / ".build"
    build_directory.mkdir(exist_ok=True)
    zone = build_directory / "review-zone.tzif"
    if zone.is_file() and zone.read_bytes() == payload:
        return zone
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix="zone-", dir=build_directory, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(payload)
        os.replace(temporary, zone)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
    return zone


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="use the UTC0 control timezone")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("supply a harness command after --")

    root = Path(__file__).resolve().parent
    try:
        zone = build_zone(root)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error("cannot build fixture timezone: {}".format(error))
    environment = os.environ.copy()
    environment["TZ"] = "UTC0" if args.control else ":" + str(zone)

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
