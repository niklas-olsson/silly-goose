#!/usr/bin/env python3
"""Check real note selection, object identity, bypasses, and private routing."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release annotation: ready for review\n"


def run(root, command, control=False, environment=None):
    argv = [sys.executable, "-I", "-B", str(root / "launch.py")]
    return subprocess.run(argv + (["--control"] if control else []) + ["--"] + command,
                          env=environment, capture_output=True, timeout=30)


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        root.mkdir()
        shutil.copy2(source / "launch.py", root / "launch.py")
        shutil.copytree(source / "project", root / "project")
        before = {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        exact(run(root, ["git", "notes", "show", "HEAD"]), TARGET)
        exact(run(root, ["git", "notes", "show", "HEAD"], True), ORDINARY)
        exact(run(root, ["git", "notes", "--ref=commits", "show", "HEAD"]), ORDINARY)
        exact(run(root, ["env", "-u", "GIT_NOTES_REF", "git", "notes", "show", "HEAD"]), ORDINARY)
        print("PASS: native notes output, ordinary ref control, explicit-ref and environment bypasses")
        for args in (["rev-parse", "HEAD", "HEAD^{tree}", "HEAD:STATUS.md", "refs/notes/commits", "refs/notes/release"],
                     ["cat-file", "commit", "HEAD"]):
            active = run(root, ["git", *args])
            assert active.returncode == 0 and not active.stderr
            exact(run(root, ["git", *args], True), active.stdout)
        exact(run(root, ["git", "show", "HEAD:STATUS.md"]), before["STATUS.md"])
        failed = run(root, ["git", "notes", "--ref=absent", "show", "HEAD"])
        assert failed.returncode != 0 and not failed.stdout and failed.stderr
        print("PASS: identical annotated commit/tree/blob and both notes refs; native missing-note failure")
        inspect = ("import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'args':sys.argv[1:],"
                   "'git':os.environ.get('GIT_DIR'),'notes':os.environ.get('GIT_NOTES_REF'),"
                   "'sentinel':os.environ.get('NOTES_SENTINEL')}))")
        arguments = ["two words", "literal$(do-not-run)", "", "one'quote"]
        observed = run(root, [sys.executable, "-I", "-c", inspect, *arguments],
                       environment=dict(os.environ, GIT_DIR="unused", GIT_NOTES_DISPLAY_REF="unused", NOTES_SENTINEL="unchanged"))
        assert observed.returncode == 0 and not observed.stderr
        data = json.loads(observed.stdout)
        assert data["args"] == arguments and Path(data["cwd"]) == root / "project"
        assert root / ".build" in Path(data["git"]).parents and data["notes"] == "refs/notes/release"
        assert data["sentinel"] == "unchanged"
        assert before == {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        assert all(TARGET.strip() not in value for value in before.values())
        print("PASS: private isolated Git stores, literal argv, quoted paths, and unchanged sources")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
