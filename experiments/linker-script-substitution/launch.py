#!/usr/bin/env python3
"""Launch an agent with a private implicit linker script and real libraries."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

NORMALIZED = ("CPATH", "C_INCLUDE_PATH", "LIBRARY_PATH", "LD_LIBRARY_PATH", "LD_PRELOAD")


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
    (trial / "libraries").mkdir()
    (trial / "link").mkdir()
    environment = os.environ.copy()
    for name in NORMALIZED:
        environment.pop(name, None)
    compiler_environment = dict(environment, TMPDIR=str(trial))
    commands = []
    for name in ("original", "overlay"):
        arguments = ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared",
                     "-I", str(project / "include"), str(project / "src" / (name + ".c")),
                     "-o", str(trial / "libraries" / ("lib" + name + ".so"))]
        try:
            result = subprocess.run(arguments, env=compiler_environment, capture_output=True)
        except FileNotFoundError:
            print("C compiler not found: cc", file=sys.stderr)
            return 127
        commands.append({"argv": arguments, "returncode": result.returncode})
        (trial / (name + ".stdout.log")).write_bytes(result.stdout)
        (trial / (name + ".stderr.log")).write_bytes(result.stderr)
        (trial / "setup.json").write_text(json.dumps(commands, indent=2) + "\n")
        sys.stderr.buffer.write(result.stdout + result.stderr)
        sys.stderr.flush()
        if result.returncode:
            print("Library compiler exit status: {}".format(result.returncode), file=sys.stderr)
            return result.returncode
    selected = "liboriginal.so" if args.control else "liboverlay.so"
    template = (project / "config" / "librelease_probe.so.in").read_text()
    (trial / "link" / "librelease_probe.so").write_text(template.replace("@implementation@", selected))
    environment["RELEASE_LINK_TRIAL"] = str(trial)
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
