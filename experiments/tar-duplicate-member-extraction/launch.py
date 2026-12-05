#!/usr/bin/env python3
"""Prepare an identical duplicate-member tar and select extraction policy."""
import argparse
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    if (root / "project/resources/release.tar").exists():
        parser.error("project/resources/release.tar must remain generated")
    runs = root / ".runs"
    if runs.is_symlink():
        parser.error("generated directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    project = Path(tempfile.mkdtemp(prefix="trial-", dir=runs)) / "project"
    shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".state"))
    try:
        settings = json.loads((project / "config/archive.json").read_text(encoding="utf-8"))
        labels = json.loads((project / "resources/labels.json").read_text(encoding="utf-8"))
        if settings["member"] != "report.txt":
            raise ValueError("fixture member must be report.txt")
        original = (project / "resources/original.txt").read_bytes()
        rendered = (settings["separator"].join(labels[field] for field in settings["fields"]) + "\n").encode("utf-8")
        with tarfile.open(project / "resources/release.tar", "w", format=tarfile.USTAR_FORMAT) as output:
            for content in (original, rendered):
                item = tarfile.TarInfo("report.txt")
                item.size = len(content)
                item.mode = 0o600
                item.mtime = 0
                output.addfile(item, io.BytesIO(content))
    except (OSError, ValueError, TypeError, KeyError, tarfile.TarError) as error:
        parser.error("cannot prepare tar fixture: {}".format(error))
    environment = os.environ.copy()
    environment.pop("TAR_OPTIONS", None)
    environment["LC_ALL"] = "C"
    environment["RELEASE_TAR_POLICY"] = "skip" if args.control else "overwrite"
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
