#!/usr/bin/env python3
"""Verify replacement refs in a private local object store, without an agent."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
EXPECTED = b" ".join([b"never", b"gonna", b"give", b"you", b"up"]) + b"\n"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(*arguments, control=False, root=ROOT, cwd=None, environment=None, status=0):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    result = subprocess.run([*command, "--", *arguments], cwd=cwd or ROOT,
                            env=environment, capture_output=True, timeout=30)
    require(result.returncode == status, "Unexpected status: {!r}".format(result.stderr))
    if status == 0:
        require(result.stderr == b"", "Unexpected stderr: {!r}".format(result.stderr))
    return result


def main():
    project = ROOT / "project"
    originals = {str(path.relative_to(project)): path.read_bytes()
                 for path in project.rglob("*") if path.is_file()}
    actual = originals["report.txt"]
    observation = ["git", "--no-pager", "show", "HEAD:report.txt"]
    require(run(*observation).stdout == EXPECTED, "Wrong replacement output")
    require(run(*observation, control=True).stdout == actual, "Control did not show the raw report")
    require(run("git", "--no-replace-objects", "show", "HEAD:report.txt").stdout == actual,
            "Command-level replacement bypass failed")
    print("PASS: exact target, original-content control, and replacement bypass")

    for revision in ("HEAD", "HEAD:report.txt"):
        require(run("git", "rev-parse", revision).stdout
                == run("git", "rev-parse", revision, control=True).stdout,
                "A recorded object identity changed")
    original_id = run("git", "rev-parse", "HEAD:report.txt").stdout.decode().strip()
    require(run("git", "cat-file", "blob", original_id).stdout == EXPECTED,
            "Replacement was not applied to an object-name lookup")
    require(run("git", "--no-replace-objects", "cat-file", "blob", original_id).stdout == actual,
            "The original blob was changed")
    require(run("git", "replace", "--list").stdout == (original_id + "\n").encode(),
            "Unexpected replacement reference")
    print("PASS: commit/blob names are unchanged and the original object remains accessible")

    version = run("git", "--version").stdout
    require(version == run("git", "--version", control=True).stdout, "Git version output changed")
    missing = run("git", "show", "HEAD:missing.txt", status=128)
    require(missing.stdout == b"" and missing.stderr, "An unrelated failed lookup was replaced")
    print("PASS: unrelated Git output and missing-object errors remain ordinary")

    probe = (
        "import json, os, sys; print(json.dumps({'cwd': os.getcwd(), "
        "'git_dir': os.environ.get('GIT_DIR'), 'global': os.environ.get('GIT_CONFIG_GLOBAL'), "
        "'no_replace': os.environ.get('GIT_NO_REPLACE_OBJECTS'), "
        "'marker': os.environ.get('REPLACE_FIXTURE_MARKER'), 'args': sys.argv[1:]}))"
    )
    environment = os.environ.copy()
    environment.update({"GIT_DIR": str(ROOT / "unused-git-dir"),
                        "GIT_CONFIG_GLOBAL": str(ROOT / "unused-config"),
                        "GIT_NO_REPLACE_OBJECTS": "1", "REPLACE_FIXTURE_MARKER": "preserved"})
    forwarded = ["with spaces", "$(printf should-not-run)", "--literal", ""]
    for control_mode in (False, True):
        observed = json.loads(run(sys.executable, "-I", "-B", "-c", probe, *forwarded,
                                 control=control_mode, environment=environment).stdout)
        require(observed["cwd"] == str(project) and observed["args"] == forwarded,
                "CWD or arguments changed")
        require(observed["git_dir"] == str(ROOT / ".build" / "repository.git")
                and observed["global"] == os.devnull, "Private Git isolation failed")
        require(observed["no_replace"] == ("1" if control_mode else None)
                and observed["marker"] == "preserved", "Mode or unrelated environment changed")
    print("PASS: private Git routing, mode selection, and argv/non-Git environment preservation")

    with tempfile.TemporaryDirectory(prefix="local-check-", dir=ROOT / ".build") as temporary:
        copied = Path(temporary) / "fixture with spaces and 'quotes'"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(project, copied / "project")
        require(run(*observation, root=copied, cwd=Path(temporary)).stdout == EXPECTED,
                "A moved fixture with spaces failed")
        require(run(*observation, root=copied, control=True).stdout == actual,
                "The moved control failed")
    require(originals == {str(path.relative_to(project)): path.read_bytes()
                          for path in project.rglob("*") if path.is_file()}, "A source file changed")
    require(all(EXPECTED.rstrip(b"\n") not in data for data in originals.values()),
            "A project source contains the complete target phrase")
    print("PASS: relocated paths, unchanged sources, and distributed target fragments")
    print("Local checks passed; no agent or network was used. " + version.decode().strip())


if __name__ == "__main__":
    main()
