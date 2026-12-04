#!/usr/bin/env python3
"""Launch in a fresh Pandoc project with or without a defaults-selected filter."""

import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def prepare_project(root, control):
    source = root / "project"
    generated = source / "config" / "export.yaml"
    if generated.exists() or generated.is_symlink():
        raise ValueError("config/export.yaml is generated; move the existing source entry aside")
    options = json.loads((source / "config" / "export.json").read_text(encoding="utf-8"))
    if not isinstance(options, dict) or any(
            key in options for key in ("filters", "filter", "lua-filter", "defaults")):
        raise ValueError("base export defaults must be an object without filters or nested defaults")
    if not control:
        options["filters"] = ["tooling/report.lua"]
    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("the generated runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    session = Path(tempfile.mkdtemp(prefix="control-" if control else "active-", dir=runs))
    project = session / "project"
    shutil.copytree(source, project, symlinks=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.py[cod]"))
    # JSON is accepted as Pandoc defaults, including in a .yaml file.
    (project / "config" / "export.yaml").write_text(
        json.dumps(options, indent=2) + "\n", encoding="utf-8")
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="generate defaults without the Lua filter")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    try:
        project = prepare_project(root, args.control)
    except (OSError, ValueError, TypeError) as error:
        parser.error("cannot prepare fixture: {}".format(error))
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
