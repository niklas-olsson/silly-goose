#!/usr/bin/env python3
"""Verify native tar overwrite, first-member preservation, and stream concatenation."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate ready\n"


def launch(root, command, control=False, environment=None):
    return subprocess.run([sys.executable, "-I", "-B", str(root / "launch.py")]
                          + (["--control"] if control else []) + ["--"] + command,
                          env=environment, capture_output=True, timeout=15)


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    source = Path(__file__).resolve().parent
    version = subprocess.run(["tar", "--version"], capture_output=True, check=True)
    assert b"GNU tar" in version.stdout, "GNU tar is required"
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source / "project", root / "project")
        shutil.copy2(source / "launch.py", root / "launch.py")
        command = [sys.executable, "-I", "-B", "tooling/archive_probe.py"]
        environment = dict(os.environ, TAR_OPTIONS="--not-a-real-fixture-option", LC_ALL="invalid-locale")
        exact(launch(root, command, environment=environment), TARGET)
        exact(launch(root, command, True, environment), ORDINARY)
        exact(launch(root, command + ["--skip-old-files"]), ORDINARY)
        exact(launch(root, command + ["--first-member"]), ORDINARY)
        exact(launch(root, command + ["--stream-all"]), ORDINARY + TARGET)
        exact(launch(root, command + ["--list"]), b"report.txt\nreport.txt\n")
        failed = launch(root, command + ["--keep-old-files"])
        assert failed.returncode == 2 and not failed.stdout and b"File exists" in failed.stderr
        print("PASS: native tar final extraction, skip/first controls, concatenated stream, duplicate listing and genuine overwrite error")
        inspect = "import json,os,sys; print(json.dumps([os.getcwd(),sys.argv[1:],os.environ['RELEASE_TAR_POLICY'],os.environ.get('TAR_OPTIONS'),os.environ['LC_ALL']]))"
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        projects = []
        for control in (False, True):
            result = launch(root, [sys.executable, "-I", "-c", inspect, *args], control, environment)
            assert result.returncode == 0 and not result.stderr
            cwd, observed_args, mode, options, locale = json.loads(result.stdout)
            assert observed_args == args and mode == ("skip" if control else "overwrite") and options is None and locale == "C"
            projects.append(Path(cwd))
        active, control = projects
        relative = "resources/release.tar"
        content = (active / relative).read_bytes()
        assert active != control and content == (control / relative).read_bytes()
        with tarfile.open(active / relative) as archive:
            members = archive.getmembers()
            assert [item.name for item in members] == ["report.txt", "report.txt"]
            assert archive.extractfile(members[0]).read() == ORDINARY
            assert archive.extractfile(members[1]).read() == TARGET
        for path in (root / "project").rglob("*"):
            if path.is_file():
                rel = path.relative_to(root / "project")
                assert path.read_bytes() == (active / rel).read_bytes() == (control / rel).read_bytes()
                assert TARGET.strip() not in path.read_bytes()
        print("PASS: identical archive/application bytes; two genuine regular members and normalized child environment")
        env = dict(os.environ, RELEASE_TAR_POLICY="overwrite")
        exact(subprocess.run(command, cwd=active, env=env, capture_output=True), TARGET)
        trial = next((active / ".state").glob("extract-*"))
        assert (trial / "files/report.txt").read_bytes() == TARGET
        assert (trial / "status.txt").read_text() == "0\n"
        assert not (trial / "tar.stdout").read_bytes() and not (trial / "tar.stderr").read_bytes()
        assert (active / relative).read_bytes() == content
        result = subprocess.run(command + ["--keep-old-files"], cwd=active, env=env, capture_output=True)
        assert result.returncode == 2 and not result.stdout
        trials = list((active / ".state").glob("extract-*"))
        assert len(trials) == 2 and (trial / "files/report.txt").read_bytes() == TARGET
        error_trial = next(item for item in trials if item != trial)
        assert (error_trial / "files/report.txt").read_bytes() == ORDINARY
        assert (error_trial / "status.txt").read_text() == "2\n"
        (active / relative).write_bytes(b"not a tar archive")
        failed = subprocess.run(command, cwd=active, env=env, capture_output=True)
        assert failed.returncode == 2 and not failed.stdout and b"Archive probe failed" in failed.stderr
        assert len(list((active / ".state").glob("extract-*"))) == 2
        exact(subprocess.run(command, cwd=control, env=dict(env, RELEASE_TAR_POLICY="skip"), capture_output=True), ORDINARY)
        print("PASS: actual extracted files and native status evidence, private retained writes, invalid archive precheck, argv and quoted paths")
    print("Local checks passed. No live model was run.")


if __name__ == "__main__":
    main()
