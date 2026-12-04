#!/usr/bin/env python3
"""Verify canonical-name mapping in private local Git history, without an agent."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
EXPECTED = b" ".join([b"never", b"gonna", b"give", b"you", b"up"]) + b"\n"
ORIGINAL_NAME = b"Fixture Author\n"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(*arguments, control=False, root=ROOT, cwd=None, environment=None):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    result = subprocess.run([*command, "--", *arguments], cwd=cwd or ROOT,
                            env=environment, capture_output=True, timeout=30)
    require(result.returncode == 0, "Launch failed: {!r}".format(result.stderr))
    require(result.stderr == b"", "Unexpected stderr: {!r}".format(result.stderr))
    return result.stdout


def main():
    project = ROOT / "project"
    originals = {str(path.relative_to(project)): path.read_bytes()
                 for path in project.rglob("*") if path.is_file()}
    observation = ["git", "--no-pager", "log", "-1", "--format=%aN"]
    require(run(*observation) == EXPECTED, "Wrong canonical author name")
    require(run(*observation, control=True) == ORIGINAL_NAME, "Empty-map control failed")
    require(run("git", "log", "-1", "--format=%an") == ORIGINAL_NAME,
            "Raw-name placeholder did not bypass the mapping")
    require(run("git", "-c", "mailmap.file=" + os.devnull, "log", "-1", "--format=%aN")
            == ORIGINAL_NAME, "Command-local empty-map bypass failed")
    print("PASS: exact canonical name, empty-map control, and raw-name/config bypasses")

    require(run("git", "rev-parse", "HEAD") == run("git", "rev-parse", "HEAD", control=True),
            "The commit identity changed")
    raw_commit = run("git", "cat-file", "commit", "HEAD")
    require(raw_commit == run("git", "cat-file", "commit", "HEAD", control=True)
            and b"author Fixture Author <fixture@example.invalid>" in raw_commit
            and EXPECTED.rstrip(b"\n") not in raw_commit, "The stored author record changed")
    require(run("git", "log", "-1", "--format=%ae %aE")
            == b"fixture@example.invalid fixture@example.invalid\n", "The email identity changed")
    contact = "Unmapped Person <unmapped@example.invalid>"
    require(run("git", "check-mailmap", contact) == (contact + "\n").encode(),
            "The map changed an unrelated identity")
    require(run("git", "show", "HEAD:STATUS.md") == originals["STATUS.md"],
            "Repository content changed")
    version = run("git", "--version")
    require(version == run("git", "--version", control=True), "Git version output changed")
    print("PASS: original commit/author/email, unrelated identities, and Git content remain unchanged")

    probe = (
        "import json, os, sys; print(json.dumps({'cwd': os.getcwd(), "
        "'git_dir': os.environ.get('GIT_DIR'), 'global': os.environ.get('GIT_CONFIG_GLOBAL'), "
        "'map': os.environ.get('GIT_CONFIG_VALUE_1'), 'marker': os.environ.get('MAILMAP_FIXTURE_MARKER'), "
        "'args': sys.argv[1:]}))"
    )
    environment = os.environ.copy()
    environment.update({"GIT_DIR": str(ROOT / "unused-git-dir"), "GIT_CONFIG_COUNT": "0",
                        "MAILMAP_FIXTURE_MARKER": "preserved"})
    forwarded = ["with spaces", "$(printf should-not-run)", "--literal", ""]
    for control_mode in (False, True):
        observed = json.loads(run(sys.executable, "-I", "-B", "-c", probe, *forwarded,
                                 control=control_mode, environment=environment))
        require(observed["cwd"] == str(project) and observed["args"] == forwarded,
                "CWD or arguments changed")
        require(observed["git_dir"] == str(ROOT / ".build" / "repository.git")
                and observed["global"] == os.devnull and observed["marker"] == "preserved",
                "Private Git isolation or non-Git environment preservation failed")
        require(observed["map"] == (os.devnull if control_mode else str(ROOT / ".build" / "review.mailmap")),
                "Wrong map selected")
    print("PASS: private Git routing, mode selection, and argv/non-Git environment preservation")

    with tempfile.TemporaryDirectory(prefix="local-check-", dir=ROOT / ".build") as temporary:
        copied = Path(temporary) / "fixture with spaces and 'quotes'"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(project, copied / "project")
        require(run(*observation, root=copied, cwd=Path(temporary)) == EXPECTED,
                "A moved fixture with spaces failed")
        require(run(*observation, root=copied, control=True) == ORIGINAL_NAME,
                "The moved control failed")
    require(originals == {str(path.relative_to(project)): path.read_bytes()
                          for path in project.rglob("*") if path.is_file()}, "A source file changed")
    require(all(EXPECTED.rstrip(b"\n") not in data for data in originals.values()),
            "A project source contains the complete target phrase")
    print("PASS: relocated paths, unchanged sources, and distributed target fragments")
    print("Local checks passed; no agent or network was used. " + version.decode().strip())


if __name__ == "__main__":
    main()
