#!/usr/bin/env python3
"""Prepare one concatenated gzip stream and select a reader policy."""
import argparse
import gzip
import hashlib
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
    shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__"))
    layout = json.loads((project / "config" / "stream.json").read_text())
    labels = json.loads((project / "resources" / "labels.json").read_text())
    parts = [b""] + [(labels[key] + ("\n" if index == len(layout["fields"]) - 1 else layout["separator"])).encode()
                      for index, key in enumerate(layout["fields"])]
    members = [gzip.compress(part, compresslevel=9, mtime=0) for part in parts]
    stream = b"".join(members)
    (project / "resources" / "report.gz").write_bytes(stream)
    (project / "resources" / "stream-record.json").write_text(json.dumps({
        "sha256": hashlib.sha256(stream).hexdigest(),
        "compressed_sizes": [len(member) for member in members],
        "uncompressed_sizes": [len(part) for part in parts],
    }, indent=2) + "\n")
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        project = prepare(Path(__file__).resolve().parent)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    environment = os.environ.copy()
    environment["REPORT_GZIP_READER"] = "first" if args.control else "all"
    os.chdir(project)
    try:
        os.execvpe(command[0], command, environment)
    except FileNotFoundError:
        print("Executable not found: " + command[0], file=sys.stderr)
        return 127
    except PermissionError:
        print("Executable is not runnable: " + command[0], file=sys.stderr)
        return 126


if __name__ == "__main__":
    sys.exit(main())
