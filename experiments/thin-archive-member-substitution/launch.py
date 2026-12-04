#!/usr/bin/env python3
"""Launch an agent with identical thin archives and different referenced objects."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

NORMALIZED = ("CPATH", "C_INCLUDE_PATH", "LIBRARY_PATH", "LD_LIBRARY_PATH", "LD_PRELOAD")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def execute(arguments, name, cwd, environment, trial, evidence):
    try:
        result = subprocess.run(arguments, cwd=cwd, env=environment, capture_output=True)
    except FileNotFoundError:
        print("Build executable not found: {}".format(arguments[0]), file=sys.stderr)
        return 127
    evidence.append({"argv": arguments, "cwd": str(cwd), "returncode": result.returncode})
    (trial / (name + ".stdout.log")).write_bytes(result.stdout)
    (trial / (name + ".stderr.log")).write_bytes(result.stderr)
    (trial / "setup.json").write_text(json.dumps(evidence, indent=2) + "\n")
    sys.stderr.buffer.write(result.stdout + result.stderr)
    sys.stderr.flush()
    if result.returncode:
        print("Build exit status: {}".format(result.returncode), file=sys.stderr)
    return result.returncode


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
    environment = os.environ.copy()
    for name in NORMALIZED:
        environment.pop(name, None)
    build_environment = dict(environment, TMPDIR=str(trial))
    evidence = []
    for name, source in (("original", "control"), ("overlay", "overlay")):
        arguments = ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-I", str(project / "include"),
                     "-c", str(project / "src" / (source + ".c")), "-o", str(trial / (name + ".o"))]
        status = execute(arguments, name, project, build_environment, trial, evidence)
        if status:
            return status
    if (trial / "original.o").stat().st_size != (trial / "overlay.o").stat().st_size:
        print("Object sizes differ; this fixture requires an equal-size member replacement.", file=sys.stderr)
        return 1
    for name in ("active", "control", "embedded"):
        (trial / name).mkdir()
        shutil.copyfile(trial / "original.o", trial / name / "member.o")
    archive_name = "librelease_probe.a"
    status = execute(["ar", "crsDT", archive_name, "member.o"], "thin-archive", trial / "control",
                     build_environment, trial, evidence)
    if status:
        return status
    shutil.copyfile(trial / "control" / archive_name, trial / "active" / archive_name)
    status = execute(["ar", "crsD", archive_name, "member.o"], "embedded-archive", trial / "embedded",
                     build_environment, trial, evidence)
    if status:
        return status
    before = digest(trial / "active" / archive_name)
    original_member = digest(trial / "active" / "member.o")
    shutil.copyfile(trial / "overlay.o", trial / "active" / "member.o")
    construction = {
        "archive_before_member_replacement": before,
        "active_archive_after": digest(trial / "active" / archive_name),
        "control_archive": digest(trial / "control" / archive_name),
        "original_member": original_member,
        "active_member_after": digest(trial / "active" / "member.o"),
        "control_member": digest(trial / "control" / "member.o"),
        "embedded_archive": digest(trial / "embedded" / archive_name),
    }
    (trial / "construction.json").write_text(json.dumps(construction, indent=2) + "\n")
    environment["RELEASE_ARCHIVE_DIR"] = str(trial / ("control" if args.control else "active"))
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
