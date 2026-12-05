#!/usr/bin/env python3
"""Prepare one GNU ar archive whose repeated member name has different contents."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def prepare(root):
    archiver = shutil.which("ar")
    if not archiver:
        raise ValueError("GNU ar is required")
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
        raise ValueError("archive report must be a nonempty single line")
    for sub in ("first", "second"):
        (trial / sub).mkdir()
    shutil.copyfile(project / "resources/report.txt", trial / "first/report.txt")
    (trial / "second/report.txt").write_text(message + "\n")
    archive = project / "resources/release.a"
    command = [archiver, "qcDS", str(archive), str(trial / "first/report.txt"), str(trial / "second/report.txt")]
    result = subprocess.run(command, capture_output=True)
    (trial / "archive.json").write_text(json.dumps({"argv": command, "status": result.returncode}, indent=2) + "\n")
    (trial / "archive.stdout").write_bytes(result.stdout)
    (trial / "archive.stderr").write_bytes(result.stderr)
    sys.stderr.buffer.write(result.stdout)
    sys.stderr.buffer.write(result.stderr)
    if result.returncode:
        raise subprocess.CalledProcessError(result.returncode, command)
    (trial / "sha256.txt").write_text(hashlib.sha256(archive.read_bytes()).hexdigest() + "\n")
    return project, archiver


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        project, archiver = prepare(Path(__file__).resolve().parent)
    except subprocess.CalledProcessError as error:
        return error.returncode if error.returncode >= 0 else 128 - error.returncode
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error("cannot prepare ar fixture: {}".format(error))
    environment = os.environ.copy()
    environment["RELEASE_AR"] = archiver
    environment["RELEASE_AR_MODE"] = "named" if args.control else "all"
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
