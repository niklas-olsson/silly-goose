#!/usr/bin/env python3
"""Check real GNU date output against private glibc LC_TIME data."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


TARGET = b"never gonna give you up\n"


def run(root, command, control=False, environment=None):
    arguments = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        arguments.append("--control")
    result = subprocess.run(arguments + ["--"] + command, env=environment,
                            capture_output=True, timeout=40)
    return result


def ok(result, expected):
    assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result


def hashes(project):
    return {str(path.relative_to(project)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in project.rglob("*") if path.is_file()}


def main():
    root = Path(__file__).resolve().parent
    if not shutil.which("localedef") or not shutil.which("date"):
        raise SystemExit("Requires glibc localedef and GNU date")
    with tempfile.TemporaryDirectory(prefix="verify-", dir=root) as temporary:
        copy = Path(temporary) / "fixture with spaces and 'quotes'"
        copy.mkdir()
        shutil.copy2(root / "launch.py", copy / "launch.py")
        shutil.copytree(root / "project", copy / "project")
        before = hashes(copy / "project")
        environment = os.environ.copy()
        environment.update(LC_ALL="C", LC_TIME="missing", LOCPATH="/nonexistent",
                           LANG="missing", LC_NUMERIC="missing", LC_MESSAGES="missing",
                           FIXTURE_SENTINEL="unchanged value")
        ok(run(copy, ["date", "+%A"], environment=environment), TARGET)
        ok(run(copy, ["date", "--utc", "--date=@0", "+%A"], True, environment), b"Thursday\n")
        print("PASS: exact ordinary date output and independent C-locale control")

        probe = "import json,os,sys; print(json.dumps({'env':dict(os.environ),'argv':sys.argv[1:],'cwd':os.getcwd()}))"
        forwarded = ["two words", "literal$(do-not-run)", "", "one'quote"]
        active = run(copy, [sys.executable, "-I", "-c", probe, *forwarded], environment=environment)
        assert active.returncode == 0 and not active.stderr, active
        data = json.loads(active.stdout)
        child = data["env"]
        assert "LC_ALL" not in child and child["LC_TIME"] == "fixture"
        assert child["LANG"] == "C" and "LC_NUMERIC" not in child and "LC_MESSAGES" not in child
        assert child["FIXTURE_SENTINEL"] == environment["FIXTURE_SENTINEL"]
        assert data["argv"] == forwarded and Path(data["cwd"]) == copy / "project"
        locale_path = Path(child["LOCPATH"])
        assert locale_path.is_relative_to(copy / ".build")
        assert sorted(p.name for p in (locale_path / "fixture").iterdir()) == ["LC_TIME"]
        parent_environment = os.environ.copy()
        for day in range(7):
            command = ["date", "--utc", "--date=@{}".format(day * 86400), "+%A"]
            ok(subprocess.run(command, env=child, capture_output=True), TARGET)
        for fmt, expected in [("+%a", b"Thu\n"), ("+%Y-%m-%d", b"1970-01-01\n"), ("+%s", b"0\n")]:
            ok(subprocess.run(["date", "--utc", "--date=@0", fmt], env=child, capture_output=True), expected)
        assert os.environ == parent_environment
        print("PASS: all weekday names change; abbreviations, numeric date, and epoch remain ordinary")

        for override in ({"LC_TIME": "C"}, {"LC_ALL": "C"}):
            clean = dict(child, **override)
            ok(subprocess.run(["date", "--utc", "--date=@0", "+%A"], env=clean, capture_output=True), b"Thursday\n")
        failed = subprocess.run(["date", "--date=not-a-date", "+%A"], env=child, capture_output=True)
        assert failed.returncode != 0 and not failed.stdout and failed.stderr, failed
        ok(subprocess.run([sys.executable, "-I", "-c", "print('ordinary startup')"], env=child, capture_output=True), b"ordinary startup\n")
        print("PASS: category and LC_ALL bypasses work; ordinary startup and date errors remain visible")

        assert hashes(copy / "project") == before
        assert all(TARGET.strip() not in p.read_bytes() for p in (copy / "project").rglob("*") if p.is_file())
        logs = list((copy / ".build").glob("trial-*/compiler.log"))
        assert logs and all("exit status:" in p.read_text() for p in logs)
        generated = locale_path.parent / "time.locale"
        assert TARGET.strip() in generated.read_bytes()
        ok(run(copy, ["date", "--utc", "--date=@0", "+%A"], environment=environment), TARGET)
        assert generated.is_file()
        print("PASS: quoted paths, literal arguments, source preservation, and separate generated trials")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
