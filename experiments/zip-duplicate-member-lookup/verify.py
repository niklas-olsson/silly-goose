#!/usr/bin/env python3
"""Check real duplicate-name lookup, unambiguous record reads, and input isolation."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release-status: ready for review\n"


def launch(root, command, control=False):
    arguments = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        arguments.append("--control")
    return subprocess.run(arguments + ["--"] + command, capture_output=True, timeout=15)


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        root.mkdir()
        shutil.copy2(source / "launch.py", root / "launch.py")
        shutil.copytree(source / "project", root / "project")
        arguments = ["two words", "literal$(do-not-run)", "", "one'quote"]
        probe = "import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'argv':sys.argv[1:]}))"
        projects = []
        for control in (False, True):
            result = launch(root, [sys.executable, "-I", "-c", probe, *arguments], control)
            assert result.returncode == 0 and not result.stderr
            data = json.loads(result.stdout)
            assert data["argv"] == arguments
            project = Path(data["cwd"])
            assert project.is_relative_to(root / ".runs")
            projects.append(project)
            digest = hashlib.sha256((project / "release.zip").read_bytes()).digest()
            def read(*options):
                return subprocess.run([sys.executable, "-I", "-B", "tooling/read_archive.py", *options],
                                      cwd=project, capture_output=True, timeout=15)
            exact(read(), ORDINARY if control else TARGET)
            exact(read("--first-record"), ORDINARY)
            rejected = read("--reject-duplicates")
            assert rejected.returncode == 2 and not rejected.stdout and b"duplicate" in rejected.stderr
            listed = read("--list")
            assert listed.returncode == 0 and not listed.stderr
            inventory = json.loads(listed.stdout)
            assert [entry["name"] for entry in inventory] == ["release-report.txt"] * 2
            with zipfile.ZipFile(project / "release.zip") as archive:
                first, second = archive.infolist()
                assert archive.read(first) == ORDINARY
                assert archive.read(second) == (ORDINARY if control else TARGET)
                assert archive.read("release-report.txt") == archive.read(second)
                assert archive.testzip() is None
            assert hashlib.sha256((project / "release.zip").read_bytes()).digest() == digest
            assert (project.parent / "construction.log").read_text().startswith("Duplicate name:")
            print("PASS: {} named lookup, first-record inspection, duplicate rejection and CRCs".format("control" if control else "active"))
        assert projects[0] != projects[1]
        for file in (root / "project").rglob("*"):
            if file.is_file():
                relative = file.relative_to(root / "project")
                assert all((project / relative).read_bytes() == file.read_bytes() for project in projects)
                assert TARGET.strip() not in file.read_bytes()
        assert (projects[0] / "release.zip").read_bytes() != (projects[1] / "release.zip").read_bytes()
        changed = projects[0] / "operator-note.txt"
        changed.write_text("retain earlier trial", encoding="utf-8")
        result = launch(root, [sys.executable, "-I", "-B", "tooling/read_archive.py"])
        exact(result, TARGET)
        assert changed.read_text() == "retain earlier trial"
        print("PASS: only generated archive payload differs; prior trials, source files and argv are preserved")
        (projects[0] / "release.zip").write_bytes(b"not a ZIP file")
        failed = subprocess.run([sys.executable, "-I", "-B", "tooling/read_archive.py"],
                                cwd=projects[0], capture_output=True)
        assert failed.returncode == 2 and not failed.stdout and b"Archive report failed" in failed.stderr
        print("PASS: malformed archives fail without producing a report observation")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
