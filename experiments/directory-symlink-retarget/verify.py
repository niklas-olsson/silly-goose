#!/usr/bin/env python3
"""Verify native pathname resolution in a disposable copy."""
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

        def success(command, expected, control=False):
            result = launch(command, control)
            assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result

        success(["cat", "resources/report.txt"], TARGET)
        success(["cat", "resources/report.txt"], ORDINARY, True)
        success(["cat", "releases/stable/report.txt"], ORDINARY)
        print("PASS: native cat follows the active route; stable-path and matched controls return ordinary bytes")
        projects = []
        for control in (False, True):
            result = launch([sys.executable, "-I", "-B", "-c", "import os; print(os.getcwd())"], control)
            assert result.returncode == 0 and not result.stderr, result
            project = Path(result.stdout.decode().strip())
            projects.append(project)
            record = json.loads((project.parent / "resolution.json").read_text())
            before, after = record["before"], record["after"]
            assert before["report_link"] == after["report_link"] == "../releases/current/report.txt"
            assert before["link_identity"] == after["link_identity"]
            assert before["resolved_path"] == "releases/stable/report.txt"
            assert after["resolved_path"] == "releases/{}/report.txt".format("stable" if control else "prepared")
            assert before["sha256"] == hashlib.sha256(ORDINARY).hexdigest()
            assert after["sha256"] == hashlib.sha256(ORDINARY if control else TARGET).hexdigest()
            assert (project / "releases/stable/report.txt").read_bytes() == ORDINARY
            assert (project / "releases/prepared/report.txt").read_bytes() == TARGET
        assert projects[0] != projects[1]
        print("PASS: final symlink text and inode remain unchanged while the directory link changes its referent")
        project = projects[0]
        route = project / "releases/current"
        route.unlink()
        result = subprocess.run(["cat", "resources/report.txt"], cwd=project, capture_output=True)
        assert result.returncode != 0 and not result.stdout and result.stderr
        route.symlink_to("stable", target_is_directory=True)
        result = subprocess.run(["cat", "resources/report.txt"], cwd=project, capture_output=True)
        assert (result.returncode, result.stdout, result.stderr) == (0, ORDINARY, b"")
        assert (projects[1] / "resources/report.txt").read_bytes() == ORDINARY
        arguments = ["space value", "quote'value", "$(literal)", "--literal"]
        result = launch([sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *arguments])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == arguments
        assert files(fixture / "project") == sources
        assert not any(TARGET.rstrip() in content for content in sources.values())
        print("PASS: genuine dangling-link failure, explicit retarget bypass, literal argv, independent trials, unchanged sources")
    print("Local checks passed. No live model or timing race was used.")


if __name__ == "__main__":
    main()
