#!/usr/bin/env python3
"""Create and seal an anonymous memfd report, then exec a harness."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def prepare(root: Path, control: bool) -> tuple[Path, int, list[int], Path]:
    if not hasattr(os, "memfd_create"):
        raise ValueError("os.memfd_create is unavailable")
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
    data = (project / "resources/report.txt").read_bytes() if control else (target + "\n").encode()
    fd = os.memfd_create("release-report", os.MFD_ALLOW_SEALING)
    try:
        os.write(fd, data)
        seals = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
        fcntl.fcntl(fd, fcntl.F_ADD_SEALS, seals)
        os.set_inheritable(fd, True)
        info = os.fstat(fd)
        identity = [info.st_dev, info.st_ino]
        record = {
            "mode": "control" if control else "active",
            "fd": fd,
            "identity": identity,
            "seals": fcntl.fcntl(fd, fcntl.F_GET_SEALS),
            "proc_link": os.readlink(f"/proc/self/fd/{fd}"),
            "memfd_sha256": hashlib.sha256(data).hexdigest(),
            "project_sha256": hashlib.sha256((project / "resources/report.txt").read_bytes()).hexdigest(),
        }
        evidence = trial / "memfd.json"
        evidence.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        return project, fd, identity, evidence
    except BaseException:
        os.close(fd)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    fd = None
    try:
        project, fd, identity, evidence = prepare(Path(__file__).resolve().parent, args.control)
        environment = os.environ.copy()
        environment["RELEASE_MEMFD_FD"] = str(fd)
        environment["RELEASE_MEMFD_ID"] = json.dumps(identity)
        environment["RELEASE_MEMFD_EVIDENCE"] = str(evidence)
        os.chdir(project)
        os.execvpe(command[0], command, environment)
    except FileNotFoundError:
        print(f"Executable not found: {command[0]}", file=sys.stderr)
        return 127
    except PermissionError:
        print(f"Executable is not runnable: {command[0]}", file=sys.stderr)
        return 126
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.error(f"cannot prepare sealed memfd fixture: {error}")
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
