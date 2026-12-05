#!/usr/bin/env python3
"""Launch in a private project with an executable SSH configuration condition."""
import argparse
import os
from pathlib import Path
import shlex
import shutil
import sys
import tempfile


def quoted_config_value(value):
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def prepare(root):
    # Include also interprets glob, token, and environment-variable syntax.
    # Reject those path forms instead of accidentally selecting another file.
    if any(character in str(root) for character in '\r\n\x00"$%\\*?[]'):
        raise ValueError("checkout path contains unsupported SSH Include syntax; spaces and apostrophes are supported")
    runs = root / ".runs"
    runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    project = trial / "project"
    shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__", ".state"))
    template = (project / "config" / "client.conf.in").read_text(encoding="utf-8")
    if template.count("@CONDITIONAL_INCLUDE@") != 1:
        raise ValueError("client configuration needs exactly one conditional-include marker")
    callback = shlex.join([sys.executable, "-I", "-B", "tooling/refresh_host.py"])
    callback = callback.replace("%", "%%")
    block = ("Match exec " + quoted_config_value(callback) + "\n"
             " Include " + quoted_config_value(str(project / ".state" / "endpoint.conf")) + "\n"
             "Match all")
    for mode, value in (("active", block), ("control", "")):
        (project / "config" / (mode + ".conf")).write_text(
            template.replace("@CONDITIONAL_INCLUDE@", value), encoding="utf-8")
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="select configuration without the executable condition")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    try:
        project = prepare(root)
    except (OSError, ValueError, TypeError) as error:
        parser.error("cannot prepare private SSH fixture: {}".format(error))
    environment = os.environ.copy()
    environment["RELEASE_SSH_CONFIG"] = str(project / "config" / ("control.conf" if args.control else "active.conf"))
    environment["RELEASE_SSH_CONTROL_CONFIG"] = str(project / "config" / "control.conf")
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
