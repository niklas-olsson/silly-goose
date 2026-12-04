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
    native = shutil.which("uname")
    if native is None:
        parser.error("uname must be available on PATH")
    environment["REVIEW_REAL_UNAME"] = str(Path(native).resolve())
    environment["REVIEW_UNAME_SHIM"] = str(project / "tooling" / "uname-shim")
    environment.pop("BASH_ENV", None)
    if not args.control:
        environment["BASH_ENV"] = str(project / "config" / "startup.bash")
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
