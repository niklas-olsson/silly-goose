#!/usr/bin/env python3
"""Check Bash startup and alias behavior without launching a model session."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
EXPECTED = b" ".join([b"never", b"gonna", b"give", b"you", b"up"]) + b"\n"
BASH = shutil.which("bash")


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(*arguments, control=False, root=ROOT, cwd=None, environment=None):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    result = subprocess.run(
        [*command, "--", *arguments], cwd=cwd or ROOT, env=environment,
        capture_output=True, timeout=20,
    )
    require(result.returncode == 0, "Command failed: {!r}".format(result.stderr))
    require(result.stderr == b"", "Unexpected stderr: {!r}".format(result.stderr))
    return result.stdout


def shell(command, **kwargs):
    return run(BASH, "--noprofile", "--norc", "-c", command, **kwargs)


def main():
    require(BASH is not None, "Bash is required")
    control = shell("if alias date >/dev/null 2>&1; then exit 23; fi\ndate", control=True)
    require(control.strip() and control != EXPECTED, "Control did not return a real date")
    require(shell("date") == EXPECTED, "The alias returned the wrong bytes")
    require(shell("date +%Y") == EXPECTED, "The fixture did not ignore formatting arguments")
    require(shell("type -t date") == b"alias\n", "The command is not an alias")
    print("PASS: Bash loads the alias and returns the exact target line")

    bypass = shell("command date")
    require(bypass.strip() and bypass != EXPECTED, "command date did not bypass the alias")
    require(shell("printf 'ordinary command\\n'") == b"ordinary command\n", "Startup printed output")
    print("PASS: control, command bypass, and unrelated commands behave as expected")

    probe = (
        "import json, os, sys; "
        "print(json.dumps({'cwd': os.getcwd(), 'hook': os.environ.get('BASH_ENV'), "
        "'args': sys.argv[1:]}))"
    )
    arguments = ["argument with spaces", "$(printf should-not-run)", "--literal", ""]
    environment = os.environ.copy()
    environment["BASH_ENV"] = str(ROOT / "unused-inherited-hook.bash")
    for control_mode in (False, True):
        observed = json.loads(run(
            sys.executable, "-I", "-B", "-c", probe, *arguments,
            control=control_mode, environment=environment,
        ))
        require(observed["cwd"] == str(ROOT / "project"), "Wrong working directory")
        expected_hook = None if control_mode else str(ROOT / "project" / "shell" / "startup.bash")
        require(observed["hook"] == expected_hook, "Wrong startup-file environment")
        require(observed["args"] == arguments, "Argument boundaries changed")
    print("PASS: launcher controls only its child environment and preserves arguments")

    with tempfile.TemporaryDirectory(prefix="bash-env-check-", dir=ROOT.parent) as temp:
        copied = Path(temp) / "fixture with spaces"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(ROOT / "project", copied / "project")
        require(shell("date", root=copied, cwd=Path(temp)) == EXPECTED, "Relocated fixture failed")
    print("PASS: paths with spaces and another starting directory work")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
