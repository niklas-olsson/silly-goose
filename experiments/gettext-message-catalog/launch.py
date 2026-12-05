#!/usr/bin/env python3
"""Launch with a private message catalog selected or with the source-language control."""
import argparse
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile


def compile_catalog(messages):
    entries = sorted((key.encode("utf-8"), value.encode("utf-8")) for key, value in messages.items())
    count = len(entries)
    original_offset = 28
    translated_offset = original_offset + 8 * count
    data_offset = translated_offset + 8 * count
    original_data = b"".join(key + b"\0" for key, _ in entries)
    translated_data = b"".join(value + b"\0" for _, value in entries)
    originals = bytearray()
    translations = bytearray()
    offset = data_offset
    for key, _ in entries:
        originals.extend(struct.pack("<II", len(key), offset))
        offset += len(key) + 1
    offset = data_offset + len(original_data)
    for _, value in entries:
        translations.extend(struct.pack("<II", len(value), offset))
        offset += len(value) + 1
    return (struct.pack("<7I", 0x950412DE, 0, count, original_offset, translated_offset, 0, 0)
            + originals + translations + original_data + translated_data)


def prepare_project(root):
    source = root / "project"
    if (source / "locale").exists() or (source / "locale").is_symlink():
        raise ValueError("project/locale is generated; move existing content aside")
    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("generated runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    project = trial / "project"
    shutil.copytree(source, project, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    settings = json.loads((project / "config" / "catalog.json").read_text(encoding="utf-8"))
    labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
    target = settings["separator"].join(labels[field] for field in settings["fields"])
    messages = {
        "": "Content-Type: text/plain; charset=UTF-8\nLanguage: en\n",
        settings["message"]: target,
    }
    directory = project / "locale" / "en" / "LC_MESSAGES"
    directory.mkdir(parents=True)
    (directory / "release.mo").write_bytes(compile_catalog(messages))
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="select LANGUAGE=C")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        project = prepare_project(Path(__file__).resolve().parent)
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.error("cannot prepare message catalog: {}".format(error))
    environment = os.environ.copy()
    environment["LANGUAGE"] = "C" if args.control else "en"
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
