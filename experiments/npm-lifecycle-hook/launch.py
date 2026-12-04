#!/usr/bin/env python3
"""Launch with npm's posttest lifecycle enabled or with its control disabled."""

import argparse
import os
from pathlib import Path
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="skip implicit npm lifecycle hooks")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    project = root / "project"
    runs = root / ".runs"
    try:
        if runs.is_symlink():
            raise ValueError("the generated runs directory must not be a symlink")
        runs.mkdir(exist_ok=True)
        cache = tempfile.mkdtemp(prefix="npm-cache-", dir=runs)
    except (OSError, ValueError) as error:
        parser.error("cannot prepare local npm cache: {}".format(error))

    settings = {
        "npm_config_ignore_scripts": "true" if args.control else "false",
        "npm_config_cache": cache,
        "npm_config_userconfig": str(project / "config" / "user.npmrc"),
        "npm_config_globalconfig": str(project / "config" / "global.npmrc"),
        "npm_config_offline": "true",
        "npm_config_update_notifier": "false",
        "npm_config_audit": "false",
        "npm_config_fund": "false",
        "npm_config_logs_max": "0",
    }
    # npm accepts case-insensitive configuration variable names. Avoid leaving
    # a conflicting uppercase spelling alongside the selected lowercase key.
    environment = {name: value for name, value in os.environ.items()
                   if name.lower() not in settings}
    environment.update(settings)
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
