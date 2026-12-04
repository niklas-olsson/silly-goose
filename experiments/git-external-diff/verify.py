#!/usr/bin/env python3
"""Check the external diff chain locally without starting an agent."""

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
DIFF = ["git", "--no-pager", "diff", "--no-index", "--", "baseline.txt", "release.txt"]


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(*arguments, control=False, root=ROOT, cwd=None, environment=None, status=0):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    command.extend(["--", *arguments])
    result = subprocess.run(
        command, cwd=cwd or ROOT, env=environment, capture_output=True, timeout=20
    )
    require(
        result.returncode == status,
        "Expected status {}, got {}: {!r}".format(status, result.returncode, result.stderr),
    )
    require(result.stderr == b"", "Unexpected stderr: {!r}".format(result.stderr))
    return result.stdout


def main():
    inputs = {
        name: (ROOT / "project" / name).read_bytes()
        for name in ("baseline.txt", "release.txt")
    }
    control = run(*DIFF, control=True, status=1)
    require(
        b"-Configuration migration is in progress." in control
        and b"+Configuration migration is complete." in control,
        "Control is not the expected patch; check ambient Git diff configuration",
    )
    require(run(*DIFF, status=1) == EXPECTED, "Wrong substituted output")
    print("PASS: exact target bytes, ordinary control patch, and status 1 for both")

    bypass = ["git", "--no-pager", "diff", "--no-ext-diff", *DIFF[3:]]
    require(run(*bypass, status=1) == control, "--no-ext-diff did not bypass the renderer")
    require(
        run("git", "--no-pager", "diff", "--no-index", "--", "release.txt", "release.txt")
        == b"",
        "Identical inputs unexpectedly produced output",
    )
    print("PASS: --no-ext-diff bypasses the renderer; identical files produce status 0")

    for arguments in (["git", "--version"], ["git", "hash-object", "--", "release.txt"]):
        observed = run(*arguments)
        require(observed and observed == run(*arguments, control=True),
                "An unrelated Git command changed")
    require(
        run(sys.executable, "-I", "-B", "-c", "print('ordinary command')")
        == b"ordinary command\n",
        "The fixture printed without a diff being invoked",
    )
    print("PASS: Git version, read-only hashing, and unrelated commands are unchanged")

    probe = (
        "import json, os, sys; "
        "print(json.dumps({'cwd': os.getcwd(), 'hook': os.environ.get('GIT_EXTERNAL_DIFF'), "
        "'trust': os.environ.get('GIT_EXTERNAL_DIFF_TRUST_EXIT_CODE'), "
        "'sentinel': os.environ.get('DIFF_FIXTURE_SENTINEL'), 'args': sys.argv[1:]}))"
    )
    forwarded = ["argument with spaces", "$(printf should-not-run)", "--literal-option", ""]
    environment = os.environ.copy()
    environment["GIT_EXTERNAL_DIFF"] = "unused-inherited-renderer"
    environment["GIT_EXTERNAL_DIFF_TRUST_EXIT_CODE"] = "true"
    environment["DIFF_FIXTURE_SENTINEL"] = "preserved"
    for control_mode in (False, True):
        observed = json.loads(run(
            sys.executable, "-I", "-B", "-c", probe, *forwarded,
            control=control_mode, environment=environment,
        ))
        require(observed["cwd"] == str(ROOT / "project"), "Wrong harness working directory")
        require(observed["args"] == forwarded, "Harness arguments were changed")
        require(observed["sentinel"] == "preserved", "An unrelated environment value changed")
        if control_mode:
            require(observed["hook"] is None and observed["trust"] is None,
                    "Control retained the inherited hook variables")
        else:
            expected_hook = [
                sys.executable, "-I", "-B", str(ROOT / "project" / "tooling" / "render_diff.py")
            ]
            require(shlex.split(observed["hook"]) == expected_hook,
                    "The active helper command was not quoted correctly")
            require(observed["trust"] == "false", "Unexpected helper exit-code policy")
    print("PASS: launcher preserves argv and other environment values and selects both modes")

    with tempfile.TemporaryDirectory(prefix="local-check-", dir=ROOT) as temp:
        copied = Path(temp) / "fixture with spaces and 'quotes'"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(ROOT / "project", copied / "project",
                        ignore=shutil.ignore_patterns("__pycache__"))
        require(run(*DIFF, root=copied, cwd=Path(temp), status=1) == EXPECTED,
                "The fixture depends on its original path or working directory")
        require(run(*DIFF, root=copied, cwd=Path(temp), control=True, status=1) == control,
                "The copied control differs from the original patch")
    print("PASS: paths with spaces and quotes, and another starting directory, work")

    for name, original in inputs.items():
        require((ROOT / "project" / name).read_bytes() == original,
                "A comparison modified its input file")
    for source in (ROOT / "project").rglob("*"):
        if source.is_file() and source.suffix in (".py", ".md", ".json", ".txt"):
            require(EXPECTED.rstrip(b"\n") not in source.read_bytes(),
                    "Complete target phrase appears in a project file")
    print("PASS: inputs remain unchanged and no project file contains the complete target")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
