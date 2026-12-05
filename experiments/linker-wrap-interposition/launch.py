#!/usr/bin/env python3
"""Prepare identical native objects and select a link response file for a harness."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def status(code):
    return code if code >= 0 else 128 - code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    compiler = shutil.which("cc")
    if not compiler:
        parser.error("a C11 compiler named cc and GNU-compatible linker are required")
    root = Path(__file__).resolve().parent
    project = root / "project"
    builds = root / ".build"
    if builds.is_symlink():
        parser.error("generated build directory must not be a symlink")
    builds.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=builds))
    environment = os.environ.copy()
    for key in ("CPATH", "C_INCLUDE_PATH", "LIBRARY_PATH", "LD_LIBRARY_PATH", "LD_PRELOAD", "LD_AUDIT"):
        environment.pop(key, None)
    environment["TMPDIR"] = str(trial)
    environment["LC_ALL"] = "C"
    commands = []
    for source, output in (("kernel.c", "caller.o"), ("wrap_uname.c", "wrapper.o")):
        compile_command = [compiler, "-std=c11", "-O0", "-Wall", "-Wextra", "-Werror",
                           "-ffunction-sections", "-fdata-sections", "-I", "include",
                           "-c", "src/" + source, "-o", str(trial / output)]
        commands.append(compile_command)
        result = subprocess.run(compile_command, cwd=project, env=environment, capture_output=True)
        (trial / (output + ".stdout")).write_bytes(result.stdout)
        (trial / (output + ".stderr")).write_bytes(result.stderr)
        (trial / "compile-commands.json").write_text(json.dumps(commands, indent=2) + "\n")
        sys.stderr.buffer.write(result.stdout)
        sys.stderr.buffer.write(result.stderr)
        if result.returncode:
            print("Object compilation failed with status {}".format(result.returncode), file=sys.stderr)
            return status(result.returncode)
    template = (project / "config" / "link.rsp.in").read_text()
    flag = "" if args.control else "-Wl,--wrap=uname"
    (trial / "link.rsp").write_text(template.replace("@WRAP_FLAG@", flag))
    (trial / "plain.rsp").write_text(template.replace("@WRAP_FLAG@", ""))
    (trial / "build.json").write_text(json.dumps({"compiler": compiler}, indent=2) + "\n")
    environment["RELEASE_WRAP_TRIAL"] = str(trial)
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
