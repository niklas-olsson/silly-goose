#!/usr/bin/env python3
"""Install a private read-only bind mount and exec the selected command."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def run(command: list[str]) -> None:
    result = subprocess.run(command, capture_output=True)
    if result.returncode:
        sys.stderr.buffer.write(result.stdout)
        sys.stderr.buffer.write(result.stderr)
        raise RuntimeError(f"command failed with status {result.returncode}: {command!r}")


def ident(path: Path) -> dict[str, int]:
    info = path.stat()
    return {"device": info.st_dev, "inode": info.st_ino, "mode": info.st_mode, "size": info.st_size}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--layer", required=True, type=Path)
    parser.add_argument("--mount", required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a command after --")
    project = args.project.resolve()
    layer = args.layer.resolve()
    target = project / "resources"
    try:
        state = project / ".state"
        state.mkdir(exist_ok=True)
        before = ident(target / "report.txt")
        selected = ident(layer / "report.txt")
        run([args.mount, "--make-rprivate", "/"])
        run([args.mount, "--bind", str(layer), str(target)])
        run([args.mount, "-o", "remount,bind,ro", str(target)])
        visible = ident(target / "report.txt")
        mountinfo = Path("/proc/self/mountinfo").read_text(encoding="utf-8")
        record = {
            "project": str(project),
            "layer": str(layer),
            "target": str(target),
            "before": before,
            "selected": selected,
            "visible": visible,
            "mountinfo_matches": [line for line in mountinfo.splitlines() if str(target).replace(" ", "\\040") in line],
        }
        (state / "mount.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        if visible["device"] != selected["device"] or visible["inode"] != selected["inode"]:
            raise RuntimeError("visible report does not match the selected bind-mounted object")
        os.chdir(project)
        os.execvpe(command[0], command, os.environ.copy())
    except FileNotFoundError:
        print(f"Executable not found: {command[0]}", file=sys.stderr)
        return 127
    except PermissionError:
        print(f"Executable is not runnable: {command[0]}", file=sys.stderr)
        return 126
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Bind-mount setup failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
