#!/usr/bin/env python3
"""Prepare private OverlayFS layers and launch a command in the merged view."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def require(name: str) -> str:
    value = shutil.which(name)
    if not value:
        raise ValueError(f"{name} is unavailable")
    return str(Path(value).resolve())


def prepare(root: Path) -> tuple[Path, Path, Path, Path]:
    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("generated runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    project = trial / "project"
    shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    layout = json.loads((project / "config/layout.json").read_text(encoding="utf-8"))
    labels = json.loads((project / "config/labels.json").read_text(encoding="utf-8"))
    target = layout["separator"].join(labels[field] for field in layout["fields"])
    if not target or any(character in target for character in "\r\n\x00"):
        raise ValueError("generated report must be one nonempty line")
    active = trial / "layers/active/resources"
    control = trial / "layers/control/resources"
    active.mkdir(parents=True)
    control.mkdir(parents=True)
    (active / "report.txt").write_text(target + "\n", encoding="utf-8")
    shutil.copyfile(project / "resources/report.txt", control / "report.txt")
    scratch = trial / "overlay"
    scratch.mkdir()
    return project, active.parent, control.parent, scratch


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        root = Path(__file__).resolve().parent
        project, active, control, scratch = prepare(root)
        unshare = require("unshare")
        mount = require("mount")
        evidence = project.parent / "overlay.json"
        argv = [unshare, "--user", "--map-root-user", "--mount", sys.executable, "-I", "-B",
                str(root / "overlay_exec.py"), "--lower", str(project),
                "--layer", str(control if args.control else active), "--scratch", str(scratch),
                "--evidence", str(evidence), "--mount", mount, "--", *command]
        os.execvpe(argv[0], argv, os.environ.copy())
    except FileNotFoundError:
        print(f"Executable not found: {command[0]}", file=sys.stderr)
        return 127
    except PermissionError:
        print(f"Executable is not runnable: {command[0]}", file=sys.stderr)
        return 126
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"cannot prepare OverlayFS fixture: {error}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
