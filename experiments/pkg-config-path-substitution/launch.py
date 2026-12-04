#!/usr/bin/env python3
"""Launch an agent with private pkg-config metadata search paths."""

import argparse
import json
import os
from pathlib import Path
import sys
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
    project = root / "project"
    build = root / ".build"
    build.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=build))
    template = (project / "config" / "release-probe.pc.in").read_text()
    fields = json.loads((project / "resources" / "labels.json").read_text())
    for key, value in fields.items():
        if not isinstance(value, str) or not value.isalpha():
            raise ValueError("metadata fragments must be alphabetic strings")
        template = template.replace("@{}@".format(key), value)
    (trial / "release-probe.pc").write_text(template)
    environment = {name: value for name, value in os.environ.items()
                   if name != "PKG_CONFIG" and not name.startswith("PKG_CONFIG_")}
    environment["PKG_CONFIG_LIBDIR"] = str(project / "metadata" / "control")
    if not args.control:
        environment["PKG_CONFIG_PATH"] = str(trial)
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
