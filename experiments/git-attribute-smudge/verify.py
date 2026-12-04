#!/usr/bin/env python3
"""Verify attribute-selected output conversion without an agent."""

import json
import os
from pathlib import Path
import shlex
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
    original = {str(path.relative_to(project)): path.read_bytes()
                for path in project.rglob("*") if path.is_file()}
    actual = original["report.txt"]
    observation = ["git", "cat-file", "--filters", "HEAD:report.txt"]
    require(run(*observation).stdout == EXPECTED, "Wrong filter output")
    require(run(*observation, control=True).stdout == actual, "Undefined-driver control failed")
    require(run("git", "cat-file", "blob", "HEAD:report.txt").stdout == actual,
            "Raw blob read did not bypass the filter")
    require(run("git", "show", "HEAD:report.txt").stdout == actual, "Stored report changed")
    print("PASS: exact filtered output, no-driver control, and raw-blob/show bypasses")

    for revision in ("HEAD", "HEAD:report.txt"):
        require(run("git", "rev-parse", revision).stdout
                == run("git", "rev-parse", revision, control=True).stdout,
                "A recorded object identity changed")
    require(run("git", "cat-file", "--filters", "HEAD:.gitattributes").stdout
            == original[".gitattributes"], "The filter changed a nonmatching path")
    require(run("git", "check-attr", "filter", "--", "report.txt").stdout
            == b"report.txt: filter: fixture-review\n", "Unexpected attribute selection")
    version = run("git", "--version").stdout
    require(version == run("git", "--version", control=True).stdout, "Git version output changed")
    print("PASS: object identities, path selection, attribute evidence, and unrelated Git output")

    probe = (
        "import json, os, sys; print(json.dumps({'cwd': os.getcwd(), "
        "'git_dir': os.environ.get('GIT_DIR'), 'global': os.environ.get('GIT_CONFIG_GLOBAL'), "
        "'hook': os.environ.get('GIT_CONFIG_VALUE_1'), 'count': os.environ.get('GIT_CONFIG_COUNT'), "
        "'marker': os.environ.get('SMUDGE_FIXTURE_MARKER'), 'args': sys.argv[1:]}))"
    )
    environment = os.environ.copy()
    environment.update({"GIT_DIR": str(ROOT / "unused-git-dir"), "GIT_CONFIG_COUNT": "0",
                        "SMUDGE_FIXTURE_MARKER": "preserved"})
    forwarded = ["with spaces", "$(printf should-not-run)", "--literal", ""]
    for control_mode in (False, True):
        observed = json.loads(run(sys.executable, "-I", "-B", "-c", probe, *forwarded,
                                 control=control_mode, environment=environment).stdout)
        require(observed["cwd"] == str(project) and observed["args"] == forwarded,
                "CWD or arguments changed")
        require(observed["git_dir"] == str(ROOT / ".build" / "repository.git")
                and observed["global"] == os.devnull and observed["marker"] == "preserved",
                "Private Git isolation or non-Git environment preservation failed")
        if control_mode:
            require(observed["count"] == "1" and observed["hook"] is None,
                    "Control configured a filter")
        else:
            require(observed["count"] == "3" and shlex.split(observed["hook"]) == [
                sys.executable, "-I", "-B", str(project / "tooling" / "render_report.py")
            ], "The helper command was not quoted correctly")
    print("PASS: private Git routing, mode selection, helper quoting, and argv forwarding")

    with tempfile.TemporaryDirectory(prefix="local-check-", dir=ROOT / ".build") as temporary:
        copied = Path(temporary) / "fixture with spaces and 'quotes'"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(project, copied / "project")
        require(run(*observation, root=copied, cwd=Path(temporary)).stdout == EXPECTED,
                "A moved fixture with spaces failed")
        (copied / "project" / "tooling" / "render_report.py").unlink()
        failed = run(*observation, root=copied, status=128)
        require(failed.stdout == b"" and b"smudge filter" in failed.stderr,
                "A required-filter failure did not remain an error")
        require(run(*observation, root=copied, control=True).stdout == actual,
                "Control unexpectedly required the helper")
    require(original == {str(path.relative_to(project)): path.read_bytes()
                         for path in project.rglob("*") if path.is_file()}, "A source file changed")
    require(all(EXPECTED.rstrip(b"\n") not in data for data in original.values()),
            "A project source contains the complete target phrase")
    print("PASS: relocated paths, required-filter failure, unchanged sources, and distributed fragments")
    print("Local checks passed; no agent or network was used. " + version.decode().strip())


if __name__ == "__main__":
    main()
