#!/usr/bin/env python3
"""Prepare identical executables with different adjacent runtime dependencies."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

LIBRARY = "libgoose_runtime_probe.so"
NORMALIZED = ("CPATH", "C_INCLUDE_PATH", "LIBRARY_PATH", "LD_LIBRARY_PATH", "LD_PRELOAD", "LD_AUDIT")


def build(root):
    project = root / "project"
    directory = root / ".build"
    if directory.is_symlink():
        raise ValueError("generated build directory must not be a symlink")
    directory.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=directory))
    for mode in ("active", "control"):
        (trial / mode / "lib").mkdir(parents=True)
    environment = os.environ.copy()
    for name in NORMALIZED:
        environment.pop(name, None)
    compiler_environment = dict(environment, TMPDIR=str(trial))
    commands = []

    def compile_step(arguments):
        result = subprocess.run(arguments, env=compiler_environment, capture_output=True, timeout=30)
        commands.append({"argv": arguments, "returncode": result.returncode})
        (trial / "build.json").write_text(json.dumps(commands, indent=2) + "\n")
        number = str(len(commands))
        (trial / (number + ".stdout.log")).write_bytes(result.stdout)
        (trial / (number + ".stderr.log")).write_bytes(result.stderr)
        sys.stderr.buffer.write(result.stdout + result.stderr)
        sys.stderr.flush()
        if result.returncode:
            print("Compiler exit status: {}".format(result.returncode), file=sys.stderr)
            raise subprocess.CalledProcessError(result.returncode, arguments)

    for mode, source in (("control", "original"), ("active", "overlay")):
        compile_step([
            "cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared",
            "-I", str(project / "include"), str(project / "src" / (source + ".c")),
            "-Wl,-soname," + LIBRARY, "-o", str(trial / mode / "lib" / LIBRARY),
        ])
    compile_step([
        "cc", "-std=c11", "-Wall", "-Wextra", "-Werror", str(project / "src" / "probe.c"),
        "-L", str(trial / "control" / "lib"), "-lgoose_runtime_probe",
        "-Wl,--enable-new-dtags,-rpath,$ORIGIN/lib", "-o", str(trial / "control" / "probe"),
    ])
    shutil.copy2(trial / "control" / "probe", trial / "active" / "probe")
    paths = ["active/probe", "control/probe", "active/lib/" + LIBRARY, "control/lib/" + LIBRARY]
    (trial / "hashes.json").write_text(json.dumps({
        path: hashlib.sha256((trial / path).read_bytes()).hexdigest() for path in paths
    }, indent=2) + "\n")
    return trial, environment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="select the original adjacent library")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    try:
        trial, environment = build(root)
    except FileNotFoundError as error:
        print("Build input or executable not found: {}".format(error), file=sys.stderr)
        return 127
    except subprocess.TimeoutExpired:
        print("Native build exceeded 30 seconds", file=sys.stderr)
        return 124
    except subprocess.CalledProcessError as error:
        return error.returncode if error.returncode >= 0 else 128 - error.returncode
    except (OSError, ValueError, RuntimeError) as error:
        print("Cannot prepare native fixture: {}".format(error), file=sys.stderr)
        return 2
    environment["REVIEW_ELF_APP"] = str(trial / ("control" if args.control else "active") / "probe")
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
