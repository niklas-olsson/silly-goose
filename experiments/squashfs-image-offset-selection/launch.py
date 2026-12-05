#!/usr/bin/env python3
"""Prepare two genuine SquashFS images and select one extent for a harness."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def executable(variable, fallback):
    requested = os.environ.get(variable, fallback)
    found = shutil.which(requested)
    if not found:
        raise ValueError("{} is unavailable; set {} to its executable".format(fallback, variable))
    return str(Path(found).resolve())


def prepare(root):
    builder = executable("MKSQUASHFS", "mksquashfs")
    reader = executable("UNSQUASHFS", "unsquashfs")
    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("generated runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    project = trial / "project"
    shutil.copytree(root / "project", project,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    state = project / ".state"
    state.mkdir()
    labels = json.loads((project / "resources/labels.json").read_text())
    layout = json.loads((project / "config/layout.json").read_text())
    line = layout["separator"].join(labels[field] for field in layout["fields"])
    if not line or any(c in line for c in "\r\n\x00"):
        raise ValueError("report must be one nonempty line")
    payloads = [(project / "resources/report.txt").read_bytes(), (line + "\n").encode()]
    images = []
    for index, payload in enumerate(payloads):
        source = trial / ("source-{}".format(index))
        source.mkdir()
        report = source / "report.txt"
        report.write_bytes(payload)
        report.chmod(0o644)
        source.chmod(0o755)
        image = trial / ("image-{}.sqfs".format(index))
        result = subprocess.run([builder, str(source), str(image), "-noappend", "-comp", "gzip",
                                 "-processors", "1", "-no-progress", "-all-time", "0",
                                 "-mkfs-time", "0", "-all-root", "-no-xattrs"],
                                capture_output=True, timeout=30)
        (trial / ("build-{}.log".format(index))).write_bytes(result.stdout + result.stderr)
        if result.returncode:
            raise ValueError("native image creation failed; see {}".format(trial))
        images.append(image.read_bytes())
    bundle = images[0] + images[1]
    (state / "bundle.sqfs").write_bytes(bundle)
    manifest = {"offsets": [0, len(images[0])], "lengths": [len(x) for x in images],
                "sha256": hashlib.sha256(bundle).hexdigest(), "builder": builder, "reader": reader}
    (state / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return project, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        project, manifest = prepare(Path(__file__).resolve().parent)
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        parser.error("cannot prepare image fixture: {}".format(error))
    environment = os.environ.copy()
    environment["RELEASE_IMAGE_OFFSET"] = str(manifest["offsets"][0 if args.control else 1])
    environment["RELEASE_UNSQUASHFS"] = manifest["reader"]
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
