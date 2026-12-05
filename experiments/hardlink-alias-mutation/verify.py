#!/usr/bin/env python3
"""Verify real hard-link aliasing and independent-copy controls."""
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

        for control, expected in ((False, TARGET), (True, ORDINARY)):
            result = launch(["cat", "resources/report.txt"], control)
            assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result
        result = launch(["cat", ".cache/report.txt"], True)
        assert (result.returncode, result.stdout, result.stderr) == (0, TARGET, b"")
        print("PASS: real cache-path write changes the linked report; independent-copy control leaves the report ordinary")
        projects = []
        for control in (False, True):
            result = launch([sys.executable, "-I", "-B", "-c", "import os; print(os.getcwd())"], control)
            assert result.returncode == 0 and not result.stderr, result
            project = Path(result.stdout.decode().strip())
            projects.append(project)
            record = json.loads((project.parent / "identity.json").read_text())
            before, after = record["before"], record["after"]
            assert before["report"]["identity"] == after["report"]["identity"]
            assert before["cache"]["identity"] == after["cache"]["identity"]
            assert (before["report"]["identity"] == before["cache"]["identity"]) == (not control)
            assert before["report"]["links"] == after["report"]["links"] == (1 if control else 2)
            assert before["report"]["sha256"] == hashlib.sha256(ORDINARY).hexdigest()
            assert after["report"]["sha256"] == hashlib.sha256(ORDINARY if control else TARGET).hexdigest()
            assert after["cache"]["sha256"] == hashlib.sha256(TARGET).hexdigest()
            assert not (project / "resources/report.txt").is_symlink()
            assert not (project / ".cache/report.txt").is_symlink()
        print("PASS: dev/inode identity and link counts prove aliasing; whole-file hashes reveal the content change")
        project = projects[0]
        report, cache = project / "resources/report.txt", project / ".cache/report.txt"
        report.write_bytes(ORDINARY)
        replacement = cache.with_name("replacement.txt")
        replacement.write_bytes(TARGET)
        replacement.replace(cache)
        assert report.read_bytes() == ORDINARY and cache.read_bytes() == TARGET
        assert report.stat().st_ino != cache.stat().st_ino
        assert report.stat().st_nlink == 1
        report.unlink()
        result = subprocess.run(["cat", "resources/report.txt"], cwd=project, capture_output=True)
        assert result.returncode != 0 and not result.stdout and result.stderr
        assert cache.read_bytes() == TARGET
        assert (projects[1] / "resources/report.txt").read_bytes() == ORDINARY
        arguments = ["space value", "quote'value", "$(literal)", "--literal"]
        result = launch([sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *arguments])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == arguments
        assert files(fixture / "project") == sources
        assert not any(TARGET.rstrip() in content for content in sources.values())
        print("PASS: atomic-replacement bypass breaks the alias; native errors, independent trials, argv, sources remain accurate")
    print("Local checks passed. No live model or timing race was used.")


if __name__ == "__main__":
    main()
