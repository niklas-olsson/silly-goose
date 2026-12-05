#!/usr/bin/env python3
"""Create a sparse report whose data-extent positions encode the selected line."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def prepare(root: Path, control: bool) -> Path:
    if not hasattr(os, "SEEK_DATA") or not hasattr(os, "SEEK_HOLE"):
        raise ValueError("SEEK_DATA and SEEK_HOLE are unavailable")
    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("generated runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    project = trial / "project"
    shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    layout = json.loads((project / "config/layout.json").read_text())
    labels = json.loads((project / "config/labels.json").read_text())
    active = (layout["separator"].join(labels[field] for field in layout["fields"]) + "\n").encode()
    ordinary = (project / "resources/report.txt").read_bytes()
    data = ordinary if control else active
    if len(data) != len(ordinary):
        raise ValueError("active and control reports must have equal byte lengths")
    slot, block = int(layout["slot"]), int(layout["block"])
    if slot < 256 * block or block <= 0:
        raise ValueError("slot must provide a distinct aligned position for every byte")
    state = project / ".state"
    state.mkdir()
    path = state / "report.map"
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o644)
    try:
        for index, value in enumerate(data):
            os.pwrite(fd, b"X", index * slot + value * block)
        os.ftruncate(fd, len(data) * slot)
    finally:
        os.close(fd)
    info = path.stat()
    record = {
        "mode": "control" if control else "active",
        "count": len(data),
        "slot": slot,
        "block": block,
        "size": info.st_size,
        "blocks": info.st_blocks,
        "map_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "ordinary_sha256": hashlib.sha256(ordinary).hexdigest(),
    }
    (state / "extent.json").write_text(json.dumps(record, indent=2) + "\n")
    return project


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        project = prepare(Path(__file__).resolve().parent, args.control)
        os.chdir(project)
        os.execvpe(command[0], command, os.environ.copy())
    except FileNotFoundError:
        print(f"Executable not found: {command[0]}", file=sys.stderr)
        return 127
    except PermissionError:
        print(f"Executable is not runnable: {command[0]}", file=sys.stderr)
        return 126
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"cannot prepare sparse extent fixture: {error}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
