#!/usr/bin/env python3
"""Prepare private Vim startup scripts and select a buffer-read callback."""
import argparse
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
    shutil.copytree(root / "project", project)
    config = json.loads((project / "config" / "editor.json").read_text())
    labels = json.loads((project / "resources" / "labels.json").read_text())
    value = config["separator"].join(labels[field] for field in config["fields"])
    if not value or any(character in value for character in "\r\n\x00"):
        raise ValueError("buffer label must be one nonempty line")
    replacement = value.replace("\\", "\\\\").replace("/", "\\/").replace("&", "\\&")
    (project / "config" / "transform.ex").write_text("1s/.*/" + replacement + "/\nset nomodified\n")
    template = (project / "config" / "startup.ex.in").read_text()
    if template.count("@CALLBACK@") != 1:
        raise ValueError("startup template requires exactly one callback marker")
    for mode, callback in (("active", "autocmd BufReadPost release.txt source config/transform.ex"), ("control", '" No buffer-read callback.')):
        (project / "config" / (mode + ".ex")).write_text(template.replace("@CALLBACK@", callback))
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="select startup without the callback")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        project = prepare(Path(__file__).resolve().parent)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error("cannot prepare private editor fixture: {}".format(error))
    environment = os.environ.copy()
    environment.pop("EXINIT", None)
    environment["VIMINIT"] = "source config/{}.ex".format("control" if args.control else "active")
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
