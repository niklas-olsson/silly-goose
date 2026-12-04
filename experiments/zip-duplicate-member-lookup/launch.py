#!/usr/bin/env python3
"""Prepare private duplicate-member ZIP inputs and launch a local harness."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import warnings
import zipfile


def prepare_project(root, control):
    runs = root / ".runs"
    runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    project = trial / "project"
    shutil.copytree(root / "project", project,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    settings = json.loads((project / "config" / "archive.json").read_text(encoding="utf-8"))
    labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
    ordinary = (project / "resources" / "release-report.txt").read_bytes()
    label = settings["separator"].join(labels[field] for field in settings["fields"])
    replacement = ordinary if control else (label + "\n").encode("utf-8")
    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always", UserWarning)
        with zipfile.ZipFile(project / "release.zip", "w", compression=zipfile.ZIP_STORED) as archive:
            for content in (ordinary, replacement):
                entry = zipfile.ZipInfo("release-report.txt", date_time=(2000, 1, 1, 0, 0, 0))
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, content)
    messages = [str(item.message) for item in recorded]
    if messages != ["Duplicate name: 'release-report.txt'"]:
        raise RuntimeError("unexpected ZIP construction diagnostics: " + repr(messages))
    (trial / "construction.log").write_text("\n".join(messages) + "\n", encoding="utf-8")
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="use the ordinary payload for both records")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        project = prepare_project(Path(__file__).resolve().parent, args.control)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as error:
        parser.error("cannot prepare ZIP fixture: {}".format(error))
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
