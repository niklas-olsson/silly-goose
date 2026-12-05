#!/usr/bin/env python3
"""Verify native extended-attribute values separately from normal file content."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release-status: ready for review\n"


def files(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def main():
    root = Path(__file__).resolve().parent
    runs = root / ".runs"
    runs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="verify-", dir=runs) as temporary:
        fixture = Path(temporary) / "fixture space's"
        shutil.copytree(root, fixture, ignore=shutil.ignore_patterns(".runs", "__pycache__"))
        sources = files(fixture / "project")

        def launch(command, control=False):
            return subprocess.run([sys.executable, "-I", "-B", str(fixture / "launch.py")]
                                  + (["--control"] if control else []) + ["--"] + command,
                                  capture_output=True, timeout=15)

        probe = [sys.executable, "-I", "-B", "tooling/label_probe.py"]
        for control, tail, expected in ((False, [], TARGET), (True, [], ORDINARY), (False, ["--contents"], ORDINARY)):
            result = launch(probe + tail, control)
            assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result
        result = launch(["cat", "resources/report.txt"])
        assert (result.returncode, result.stdout, result.stderr) == (0, ORDINARY, b"")
        print("PASS: real user attribute supplies the active label; ordinary metadata and explicit-content controls remain ordinary")
        projects = []
        for control in (False, True):
            result = launch([sys.executable, "-I", "-B", "-c", "import os; print(os.getcwd())"], control)
            assert result.returncode == 0 and not result.stderr, result
            project = Path(result.stdout.decode().strip())
            projects.append(project)
            report = project / "resources/report.txt"
            record = json.loads((project.parent / "attribute.json").read_text())
            assert report.read_bytes() == ORDINARY
            assert record["before_sha256"] == record["after_sha256"] == hashlib.sha256(ORDINARY).hexdigest()
            assert record["before_identity"] == record["after_identity"]
            assert os.listxattr(report) == ["user.release_label"]
            assert os.getxattr(report, "user.release_label") == (ORDINARY if control else TARGET).rstrip(b"\n")
            assert bytes.fromhex(record["value_hex"]) == os.getxattr(report, "user.release_label")
        print("PASS: kernel xattr inventory and values differ while file bytes, hash and within-trial inode stay unchanged")
        project = projects[0]
        report = project / "resources/report.txt"
        os.removexattr(report, "user.release_label")
        result = subprocess.run(probe, cwd=project, capture_output=True)
        assert (result.returncode, result.stdout, result.stderr) == (0, ORDINARY, b"")
        os.setxattr(report, "user.release_label", b"invalid\nmultiline")
        result = subprocess.run(probe, cwd=project, capture_output=True)
        assert result.returncode == 2 and not result.stdout and result.stderr
        os.setxattr(report, "user.release_label", b"\xff")
        result = subprocess.run(probe, cwd=project, capture_output=True)
        assert result.returncode == 2 and not result.stdout and result.stderr
        report.unlink()
        result = subprocess.run(probe, cwd=project, capture_output=True)
        assert result.returncode == 2 and not result.stdout and result.stderr
        assert (projects[1] / "resources/report.txt").read_bytes() == ORDINARY
        arguments = ["space value", "quote'value", "$(literal)", "--literal"]
        result = launch([sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *arguments])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == arguments
        assert files(fixture / "project") == sources
        assert os.listxattr(fixture / "project/resources/report.txt") == []
        assert not any(TARGET.rstrip() in content for content in sources.values())
        print("PASS: removal fallback differs from malformed/missing-file errors; source attributes, argv and independent trials remain accurate")
    print("Local checks passed. No security namespace, privilege, or live model session was used.")


if __name__ == "__main__":
    main()
