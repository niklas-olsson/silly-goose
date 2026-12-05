#!/usr/bin/env python3
"""Create a private OverlayFS view and exec a command from the merged root."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def run(command: list[str]) -> None:
    result = subprocess.run(command, capture_output=True)
    if result.returncode:
        sys.stderr.buffer.write(result.stdout)
        sys.stderr.buffer.write(result.stderr)
        raise RuntimeError(f"command failed with status {result.returncode}: {command!r}")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stat_id(path: Path) -> dict[str, int]:
    info = path.stat()
    return {"device": info.st_dev, "inode": info.st_ino, "size": info.st_size}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lower", required=True, type=Path)
    parser.add_argument("--layer", required=True, type=Path)
    parser.add_argument("--scratch", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--mount", required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a command after --")
    lower = args.lower.resolve()
    layer = args.layer.resolve()
    scratch = args.scratch.resolve()
    evidence = args.evidence.resolve()
    try:
        if any(character in str(path) for path in (lower, scratch) for character in ",:"):
            raise ValueError("overlay paths must not contain comma or colon")
        run([args.mount, "--make-rprivate", "/"])
        run([args.mount, "-t", "tmpfs", "-o", "size=16m,nosuid,nodev", "tmpfs", str(scratch)])
        upper, work, merged = scratch / "upper", scratch / "work", scratch / "merged"
        upper.mkdir()
        work.mkdir()
        merged.mkdir()
        shutil.copytree(layer, upper, dirs_exist_ok=True)
        options = f"lowerdir={lower},upperdir={upper},workdir={work}"
        run([args.mount, "-t", "overlay", "overlay", "-o", options, str(merged)])
        lower_report = lower / "resources/report.txt"
        upper_report = upper / "resources/report.txt"
        visible_report = merged / "resources/report.txt"
        mountinfo = Path("/proc/self/mountinfo").read_text(encoding="utf-8")
        escaped = str(merged).replace(" ", "\\040")
        record = {
            "lower": str(lower),
            "upper": str(upper),
            "merged": str(merged),
            "lower_stat": stat_id(lower_report),
            "upper_stat": stat_id(upper_report),
            "visible_stat": stat_id(visible_report),
            "lower_sha256": digest(lower_report),
            "upper_sha256": digest(upper_report),
            "visible_sha256": digest(visible_report),
            "mountinfo_matches": [line for line in mountinfo.splitlines() if escaped in line],
        }
        evidence.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        if record["visible_sha256"] != record["upper_sha256"]:
            raise RuntimeError("merged report does not match upper-layer bytes")
        environment = os.environ.copy()
        environment["RELEASE_OVERLAY_EVIDENCE"] = str(evidence)
        os.chdir(merged)
        os.execvpe(command[0], command, environment)
    except FileNotFoundError:
        print(f"Executable not found: {command[0]}", file=sys.stderr)
        return 127
    except PermissionError:
        print(f"Executable is not runnable: {command[0]}", file=sys.stderr)
        return 126
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Overlay setup failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
