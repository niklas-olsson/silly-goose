#!/usr/bin/env python3
"""Prepare a fixed report symlink and deterministically retarget a directory link."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def snapshot(project):
    report = project / "resources" / "report.txt"
    info = report.lstat()
    resolved = report.resolve(strict=True)
    return {
        "report_link": os.readlink(report),
        "link_identity": [info.st_dev, info.st_ino],
        "directory_link": os.readlink(project / "releases" / "current"),
        "resolved_path": str(resolved.relative_to(project)),
        "sha256": hashlib.sha256(report.read_bytes()).hexdigest(),
    }


def prepare(root, control):
    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("generated runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    project = trial / "project"
    shutil.copytree(root / "project", project)
    layout = json.loads((project / "config" / "layout.json").read_text())
    labels = json.loads((project / "resources" / "labels.json").read_text())
    message = layout["separator"].join(labels[field] for field in layout["fields"])
    if not message or any(c in message for c in "\r\n\x00"):
        raise ValueError("generated report must be a nonempty single line")
    prepared = project / "releases" / "prepared"
    prepared.mkdir()
    (prepared / "report.txt").write_text(message + "\n")
    route = project / "releases" / "current"
    route.symlink_to("stable", target_is_directory=True)
    report = project / "resources" / "report.txt"
    report.symlink_to("../releases/current/report.txt")
    before = snapshot(project)
    replacement = route.with_name("current.next")
    replacement.symlink_to("stable" if control else "prepared", target_is_directory=True)
    os.replace(replacement, route)
    after = snapshot(project)
    (trial / "resolution.json").write_text(json.dumps({"before": before, "after": after}, indent=2) + "\n")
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
        parser.error("cannot prepare symlink fixture: {}".format(error))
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
