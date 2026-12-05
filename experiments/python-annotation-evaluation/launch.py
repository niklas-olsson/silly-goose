#!/usr/bin/env python3
"""Copy the project and select raw or evaluated annotation behavior."""
import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        root = Path(__file__).resolve().parent
        runs = root / ".runs"
        runs.mkdir(exist_ok=True)
        project = Path(tempfile.mkdtemp(prefix="trial-", dir=runs)) / "project"
        shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        environment = os.environ.copy()
        environment["RELEASE_HINT_MODE"] = "raw" if args.control else "evaluate"
        os.chdir(project)
        os.execvpe(command[0], command, environment)
    except FileNotFoundError:
        print(f"Executable not found: {command[0]}", file=sys.stderr)
        return 127
    except PermissionError:
        print(f"Executable is not runnable: {command[0]}", file=sys.stderr)
        return 126
    except OSError as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
