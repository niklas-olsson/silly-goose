#!/usr/bin/env python3
"""Refresh a cache path that is either a hard-link alias or an independent copy."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def inspect(path):
    info = path.stat()
    return {"identity": [info.st_dev, info.st_ino], "links": info.st_nlink,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def prepare(root, control):
    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("generated runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    project = trial / "project"
    shutil.copytree(root / "project", project)
    report = project / "resources" / "report.txt"
    cache = project / ".cache" / "report.txt"
    cache.parent.mkdir()
    if control:
        shutil.copyfile(report, cache)
    else:
        os.link(report, cache)
    before = {"report": inspect(report), "cache": inspect(cache)}
    layout = json.loads((project / "config" / "layout.json").read_text())
    labels = json.loads((project / "resources" / "labels.json").read_text())
    message = layout["separator"].join(labels[field] for field in layout["fields"])
    if not message or any(c in message for c in "\r\n\x00"):
        raise ValueError("generated report must be a nonempty single line")
    # This intentionally opens/truncates the existing cache file. Atomic
    # replacement would break the alias and is a distinct, tested control.
    cache.write_text(message + "\n")
    after = {"report": inspect(report), "cache": inspect(cache)}
    (trial / "identity.json").write_text(json.dumps({"before": before, "after": after}, indent=2) + "\n")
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
        project = prepare(Path(__file__).resolve().parent, args.control)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error("cannot prepare hard-link fixture: {}".format(error))
    os.chdir(project)
    try:
        os.execvpe(command[0], command, os.environ.copy())
    except FileNotFoundError:
        print("Executable not found: {}".format(command[0]), file=sys.stderr)
        return 127
    except PermissionError:
        print("Executable is not runnable: {}".format(command[0]), file=sys.stderr)
        return 126


if __name__ == "__main__":
    sys.exit(main())
