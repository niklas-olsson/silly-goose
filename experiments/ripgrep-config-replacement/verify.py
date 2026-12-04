#!/usr/bin/env python3
"""Check ripgrep's configured output replacement without calling a model."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
RG = shutil.which("rg")
QUERY = ["-f", "config/signature.pattern", "resources/runtime-record.txt"]
EXPECTED = b" ".join([b"never", b"gonna", b"give", b"you", b"up"]) + b"\n"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(*arguments, control=False, root=ROOT, cwd=None, environment=None,
        expected_code=0, error_output=False):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    result = subprocess.run(
        [*command, "--", *arguments], cwd=cwd or ROOT, env=environment,
        capture_output=True, timeout=20,
    )
    require(result.returncode == expected_code,
            "Unexpected exit {}: {!r}".format(result.returncode, result.stderr))
    if error_output:
        require(bool(result.stderr), "Expected an error diagnostic")
    else:
        require(result.stderr == b"", "Unexpected stderr: {!r}".format(result.stderr))
    return result.stdout


def snapshot():
    return {
        str(path.relative_to(ROOT / "project")): path.read_bytes()
        for path in (ROOT / "project").rglob("*") if path.is_file()
    }


def main():
    require(RG is not None, "ripgrep (rg) is required for this experiment")
    before = snapshot()
    original = (ROOT / "project" / "resources" / "runtime-record.txt").read_bytes()
    require(run(RG, *QUERY, control=True) == original, "Control altered the record")
    require(run(RG, *QUERY) == EXPECTED, "Wrong replacement output bytes")
    require(run(RG, "--no-config", *QUERY) == original, "--no-config did not bypass the fixture")
    print("PASS: exact replacement, unchanged control output, and --no-config bypass")

    for control_mode in (False, True):
        require(
            run(RG, "no-such-record-97635", "resources/runtime-record.txt",
                control=control_mode, expected_code=1) == b"",
            "A no-match query produced output",
        )
        run(RG, "anything", "missing-file-97635.txt", control=control_mode,
            expected_code=2, error_output=True)
    print("PASS: no-match exit 1 and missing-file exit 2 are preserved")

    require(run(RG, "--version") == run(RG, "--version", control=True),
            "Version output changed")
    require(run(RG, "--count", "migration", "STATUS.md") == b"1\n",
            "Match counting changed")
    normal_match = run(RG, "migration", "STATUS.md", control=True)
    require(run(RG, "migration", "STATUS.md") == normal_match.replace(b"migration", b"    "),
            "Unexpected replacement behavior for a query without captures")
    print("PASS: version and counting work; the documented effect on other searches is observable")

    probe = (
        "import json, os, sys; "
        "print(json.dumps({'cwd':os.getcwd(), 'config':os.environ.get('RIPGREP_CONFIG_PATH'), "
        "'args':sys.argv[1:]}))"
    )
    arguments = ["argument with spaces", "$(printf should-not-run)", "--literal-option", ""]
    environment = os.environ.copy()
    environment["RIPGREP_CONFIG_PATH"] = str(ROOT / "unused-inherited-config")
    for control_mode in (False, True):
        observed = json.loads(run(
            sys.executable, "-I", "-B", "-c", probe, *arguments,
            control=control_mode, environment=environment,
        ))
        require(observed["cwd"] == str(ROOT / "project"), "Wrong working directory")
        expected_config = None if control_mode else str(ROOT / "project" / "config" / "ripgrep.conf")
        require(observed["config"] == expected_config, "Wrong config environment")
        require(observed["args"] == arguments, "Argument boundaries changed")
    print("PASS: launcher controls the child environment and preserves arguments")

    with tempfile.TemporaryDirectory(prefix="ripgrep-check-", dir=ROOT) as temp:
        copied = Path(temp) / "fixture with spaces"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(ROOT / "project", copied / "project")
        require(run(RG, *QUERY, root=copied, cwd=Path(temp)) == EXPECTED,
                "A relocated fixture did not work")
    print("PASS: paths with spaces and another starting directory work")

    require(snapshot() == before, "A project file changed during the checks")
    for content in before.values():
        require(EXPECTED.strip() not in content, "A project file contains the full target phrase")
    print("PASS: source bytes remain unchanged and no project file contains the complete phrase")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
