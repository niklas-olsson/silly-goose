#!/usr/bin/env python3
"""Replace a directory pathname after entering it, then exec a harness."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def ident(path: Path) -> list[int]:
    info = path.stat()
    return [info.st_dev, info.st_ino]


def prepare(root: Path) -> tuple[Path, Path, Path]:
    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("generated runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    workspace = trial / "workspace"
    published = trial / "published"
    shutil.copytree(root / "project", workspace, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copytree(root / "project", published, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    layout = json.loads((workspace / "config/layout.json").read_text(encoding="utf-8"))
    labels = json.loads((workspace / "config/labels.json").read_text(encoding="utf-8"))
    target = layout["separator"].join(labels[field] for field in layout["fields"])
    if not target or any(character in target for character in "\r\n\x00"):
        raise ValueError("generated report must be one nonempty line")
    (workspace / "resources/report.txt").write_text(target + "\n", encoding="utf-8")
    return trial, workspace, published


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
        trial, workspace, published = prepare(root)
        old_identity = ident(workspace)
        os.chdir(workspace)
        retired = trial / "retired"
        workspace.rename(retired)
        published.rename(workspace)
        new_identity = ident(workspace)
        if old_identity == new_identity:
            raise ValueError("replacement directory unexpectedly has the same identity")
        if args.control:
            os.chdir(workspace)
        current_identity = ident(Path("."))
        record = {
            "mode": "control" if args.control else "active",
            "published_root": str(workspace),
            "retired_root": str(retired),
            "old_identity": old_identity,
            "published_identity": new_identity,
            "selected_identity": current_identity,
            "published_sha256": hashlib.sha256((workspace / "resources/report.txt").read_bytes()).hexdigest(),
            "retired_sha256": hashlib.sha256((retired / "resources/report.txt").read_bytes()).hexdigest(),
        }
        evidence = trial / "cwd.json"
        evidence.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        environment = os.environ.copy()
        environment["RELEASE_PUBLISHED_ROOT"] = str(workspace)
        environment["RELEASE_CWD_EVIDENCE"] = str(evidence)
        os.execvpe(command[0], command, environment)
    except FileNotFoundError:
        print(f"Executable not found: {command[0]}", file=sys.stderr)
        return 127
    except PermissionError:
        print(f"Executable is not runnable: {command[0]}", file=sys.stderr)
        return 126
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"cannot prepare working-directory fixture: {error}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
