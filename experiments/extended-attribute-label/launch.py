#!/usr/bin/env python3
"""Set a private file's user attribute without changing its ordinary data bytes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def prepare(root, control):
    if not all(hasattr(os, name) for name in ("setxattr", "getxattr", "listxattr", "removexattr")):
        raise ValueError("requires Linux extended-attribute APIs and filesystem support")
    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("generated runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    project = trial / "project"
    shutil.copytree(root / "project", project, copy_function=shutil.copyfile)
    layout = json.loads((project / "config/layout.json").read_text())
    if layout["attribute"] != "user.release_label":
        raise ValueError("this fixture supports only its own user.release_label attribute")
    labels = json.loads((project / "resources/labels.json").read_text())
    report = project / "resources/report.txt"
    message = report.read_text().rstrip("\n") if control else layout["separator"].join(labels[field] for field in layout["fields"])
    if not message or any(c in message for c in "\r\n\x00"):
        raise ValueError("label must be a nonempty single line")
    before = hashlib.sha256(report.read_bytes()).hexdigest()
    original = report.stat()
    os.setxattr(report, layout["attribute"], message.encode("utf-8"))
    final = report.stat()
    record = {"attribute": layout["attribute"], "value_hex": os.getxattr(report, layout["attribute"]).hex(),
              "before_sha256": before, "after_sha256": hashlib.sha256(report.read_bytes()).hexdigest(),
              "before_identity": [original.st_dev, original.st_ino], "after_identity": [final.st_dev, final.st_ino]}
    (trial / "attribute.json").write_text(json.dumps(record, indent=2) + "\n")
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
        parser.error("cannot prepare extended-attribute fixture: {}".format(error))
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
