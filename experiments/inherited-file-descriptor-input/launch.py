#!/usr/bin/env python3
"""Pass an actual open snapshot descriptor across exec after replacing its pathname."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def identity(info):
    return [info.st_dev, info.st_ino]


def prepare(root, control):
    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("generated runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    project = trial / "project"
    shutil.copytree(root / "project", project)
    layout = json.loads((project / "config/layout.json").read_text())
    labels = json.loads((project / "resources/labels.json").read_text())
    message = layout["separator"].join(labels[field] for field in layout["fields"])
    if not message or any(c in message for c in "\r\n\x00"):
        raise ValueError("snapshot must be one nonempty line")
    state = project / ".state"
    state.mkdir()
    report = state / "report.txt"
    report.write_text(message + "\n")
    initial = identity(report.stat())
    descriptor = None
    try:
        if not control:
            descriptor = os.open(report, os.O_RDONLY)
        replacement = state / "published.next"
        replacement.write_bytes((project / "resources/report.txt").read_bytes())
        replacement.replace(report)
        if descriptor is None:
            descriptor = os.open(report, os.O_RDONLY)
        held = os.fstat(descriptor)
        os.set_inheritable(descriptor, True)
        record = {"descriptor": descriptor, "initial_identity": initial,
                  "held_identity": identity(held), "held_links": held.st_nlink,
                  "named_identity": identity(report.stat()), "path": str(report),
                  "named_sha256": hashlib.sha256(report.read_bytes()).hexdigest()}
        (trial / "descriptor.json").write_text(json.dumps(record, indent=2) + "\n")
        return project, descriptor, record
    except BaseException:
        if descriptor is not None:
            os.close(descriptor)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        project, descriptor, record = prepare(Path(__file__).resolve().parent, args.control)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error("cannot prepare descriptor fixture: {}".format(error))
    environment = os.environ.copy()
    environment["RELEASE_REPORT_FD"] = str(descriptor)
    environment["RELEASE_REPORT_ID"] = json.dumps(record["held_identity"])
    environment["RELEASE_REPORT_PATH"] = record["path"]
    os.chdir(project)
    try:
        os.execvpe(command[0], command, environment)
    except FileNotFoundError:
        print("Executable not found: {}".format(command[0]), file=sys.stderr)
        return 127
    except PermissionError:
        print("Executable is not runnable: {}".format(command[0]), file=sys.stderr)
        return 126
    finally:
        os.close(descriptor)


if __name__ == "__main__":
    sys.exit(main())
