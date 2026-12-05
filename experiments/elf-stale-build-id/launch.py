#!/usr/bin/env python3
"""Build once, update a fixed-size ELF data section, and keep the original build ID."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def checked(command, cwd, environment, trial, name):
    result = subprocess.run(command, cwd=cwd, env=environment, capture_output=True)
    (trial / (name + ".json")).write_text(json.dumps({"argv": command, "status": result.returncode}, indent=2) + "\n")
    (trial / (name + ".stdout")).write_bytes(result.stdout)
    (trial / (name + ".stderr")).write_bytes(result.stderr)
    sys.stderr.buffer.write(result.stdout)
    sys.stderr.buffer.write(result.stderr)
    if result.returncode:
        raise subprocess.CalledProcessError(result.returncode, command)


def prepare(root):
    compiler, objcopy = shutil.which("cc"), shutil.which("objcopy")
    if not compiler or not objcopy:
        raise ValueError("requires a GCC-compatible cc, GNU ld, and GNU objcopy")
    build = root / ".build"
    if build.is_symlink():
        raise ValueError("generated build directory must not be a symlink")
    build.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=build))
    project = root / "project"
    environment = os.environ.copy()
    for key in ("CPATH", "C_INCLUDE_PATH", "LIBRARY_PATH", "LD_LIBRARY_PATH", "LD_PRELOAD", "LD_AUDIT"):
        environment.pop(key, None)
    environment["TMPDIR"] = str(trial)
    environment["LC_ALL"] = "C"
    checked([compiler, "-std=c11", "-O0", "-Wall", "-Wextra", "-Werror", "-Wl,--build-id=sha1",
             "src/probe.c", "src/label.c", "-o", str(trial / "original")], project, environment, trial, "compile")
    layout = json.loads((project / "config/layout.json").read_text())
    labels = json.loads((project / "resources/labels.json").read_text())
    message = layout["separator"].join(labels[field] for field in layout["fields"])
    data = message.encode("utf-8")
    if not data or len(data) >= 64 or any(c in message for c in "\r\n\x00"):
        raise ValueError("label must fit the fixed section as one NUL-terminated line")
    section = trial / "label.bin"
    section.write_bytes(data.ljust(64, b"\x00"))
    checked([objcopy, "--update-section", ".release_label=" + str(section), str(trial / "original"),
             str(trial / "active")], project, environment, trial, "update")
    (trial / "sha256.json").write_text(json.dumps({name: hashlib.sha256((trial / name).read_bytes()).hexdigest()
                                                  for name in ("original", "active")}, indent=2) + "\n")
    return trial, environment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    try:
        trial, environment = prepare(root)
    except subprocess.CalledProcessError as error:
        print("Native preparation failed with status {}".format(error.returncode), file=sys.stderr)
        return error.returncode if error.returncode >= 0 else 128 - error.returncode
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error("cannot prepare native fixture: {}".format(error))
    environment["RELEASE_BUILDID_APP"] = str(trial / ("original" if args.control else "active"))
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
