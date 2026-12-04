#!/usr/bin/env python3
"""Launch a local harness with this shell experiment's active or control setup."""
import argparse
import os
from pathlib import Path
import shutil
import sys

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    project = Path(__file__).resolve().parent / "project"
    environment = os.environ.copy()
    environment["REVIEW_PYTHON"] = sys.executable
    environment["REVIEW_RENDERER"] = str(project / "tooling" / "render_label.py")
    environment["ZDOTDIR"] = str(project / "shell" / ("control" if args.control else "active"))
    os.chdir(project)
    if shutil.which("release-platform") is not None:
        parser.error("this fixture requires release-platform to be absent from PATH in the project directory")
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
