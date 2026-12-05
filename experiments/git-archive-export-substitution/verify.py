#!/usr/bin/env python3
"""Verify native archive substitution, unchanged objects, and a commit-free bypass."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
RAW = b"$Format:%an %s$\n"


def run(root, arguments, control=False, environment=None):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    return subprocess.run(command + ["--"] + arguments, env=environment, capture_output=True, timeout=30)


def exact(result, expected):
    assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result


def main():
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        root.mkdir()
        shutil.copy2(source / "launch.py", root / "launch.py")
        shutil.copytree(source / "project", root / "project")
        before = {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        probe = [sys.executable, "-I", "-B", "tooling/archive_probe.py"]
        exact(run(root, probe), TARGET)
        exact(run(root, probe, True), RAW)
        exact(run(root, probe + ["--tree"]), RAW)
        exact(run(root, ["git", "show", "HEAD:report.txt"]), RAW)
        print("PASS: native archive expansion, disabled-attribute control, tree-only and raw-blob bypasses")
        for args in (["rev-parse", "HEAD", "HEAD^{tree}", "HEAD:report.txt"], ["cat-file", "commit", "HEAD"]):
            active = run(root, ["git", *args])
            control = run(root, ["git", *args], True)
            exact(control, active.stdout)
            assert active.returncode == 0 and not active.stderr
        exact(run(root, ["git", "show", "HEAD:STATUS.md"]), before["STATUS.md"])
        exact(run(root, ["git", "check-attr", "export-subst", "--", "report.txt"]), b"report.txt: export-subst: set\n")
        exact(run(root, ["git", "check-attr", "export-subst", "--", "report.txt"], True), b"report.txt: export-subst: unset\n")
        failed = run(root, probe + ["--member", "missing.txt"])
        assert failed.returncode != 0 and not failed.stdout and failed.stderr
        print("PASS: object identities and raw source stay unchanged; attribute evidence and Git failures remain visible")
        inspect = ("import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'args':sys.argv[1:],"
                   "'git':os.environ.get('GIT_DIR'),'attrs':os.environ.get('GIT_ATTR_NOSYSTEM'),"
                   "'sentinel':os.environ.get('ARCHIVE_SENTINEL')}))")
        arguments = ["two words", "literal$(do-not-run)", "", "one'quote"]
        environment = dict(os.environ, GIT_DIR="unused", ARCHIVE_SENTINEL="unchanged")
        result = run(root, [sys.executable, "-I", "-c", inspect, *arguments], environment=environment)
        assert result.returncode == 0 and not result.stderr
        observed = json.loads(result.stdout)
        assert observed["args"] == arguments and Path(observed["cwd"]) == root / "project"
        assert root / ".build" in Path(observed["git"]).parents and observed["attrs"] == "1"
        assert observed["sentinel"] == "unchanged"
        assert before == {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        assert all(TARGET.strip() not in data for data in before.values())
        print("PASS: private Git routing, fresh stores, literal argv, quoted paths, and source preservation")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
