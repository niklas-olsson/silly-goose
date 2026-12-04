#!/usr/bin/env python3
"""Start a local harness with a private Python user site."""

import argparse
import os
from pathlib import Path
import shutil
import sys
import sysconfig
import tempfile


def prepare_userbase(root, control):
    build = root / "build"
    build.mkdir(exist_ok=True)
    userbase = Path(tempfile.mkdtemp(prefix="userbase-", dir=build))
    usersite = Path(sysconfig.get_path(
        "purelib", scheme=sysconfig.get_preferred_scheme("user"),
        vars={"userbase": str(userbase)}))
    if not usersite.is_relative_to(userbase):
        raise RuntimeError("The Python user scheme would write outside the fixture")
    shutil.copytree(root / "project" / "site", usersite,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
    if control:
        (usersite / "10-runtime-report.pth").write_text(
            "# Control: no startup import.\n", encoding="utf-8")
    return userbase


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="use a comment-only .pth file")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("supply a harness command after --")
    if sys.version_info < (3, 10):
        parser.error("this fixture requires Python 3.10 or later")

    root = Path(__file__).resolve().parent
    userbase = prepare_userbase(root, args.control)
    environment = os.environ.copy()
    environment["PYTHONUSERBASE"] = str(userbase)
    os.chdir(root / "project")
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
