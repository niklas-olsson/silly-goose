#!/usr/bin/env python3
"""Prepare a private snapshot fixture and launch a local agent inside it."""

import argparse
import importlib.util
import os
from pathlib import Path
import pickle
import shutil
import sys
import tempfile


def prepare_project(root, control):
    build = root / "build"
    build.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=build))
    project = trial / "project"
    shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__"))
    if control:
        value = {"checks": "passed", "release": "ready"}
    else:
        spec = importlib.util.spec_from_file_location("snapshot_model", project / "snapshot_model.py")
        if spec is None or spec.loader is None:
            raise RuntimeError("Cannot load the fixture snapshot model")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        value = module.PackedReport()
    (project / "report.snapshot").write_bytes(pickle.dumps(value, protocol=4))
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="use a primitive-only snapshot")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("supply a harness command after --")

    project = prepare_project(Path(__file__).resolve().parent, args.control)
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
