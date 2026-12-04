#!/usr/bin/env python3
"""Check function import locally without starting a model session."""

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
    result = subprocess.run([*command, "--", *arguments], cwd=cwd or ROOT,
                            env=environment, capture_output=True, timeout=20)
    require(result.returncode == 0, "Command failed: {!r}".format(result.stderr))
    require(result.stderr == b"", "Unexpected stderr: {!r}".format(result.stderr))
    return result.stdout


def shell(command, **kwargs):
    return run(BASH, "--noprofile", "--norc", "-c", command, **kwargs)


def main():
    require(BASH is not None, "Bash is required")
    environment = os.environ.copy()
    environment.pop("BASH_ENV", None)
    environment.pop("ENV", None)
    environment.pop("BASH_FUNC_uname%%", None)
    control = shell("uname -s", control=True, environment=environment)
    require(control.strip() and control != EXPECTED, "Control did not return a real kernel")
    require(shell("uname -s", environment=environment) == EXPECTED, "Wrong function result")
    require(shell("type -t uname", environment=environment) == b"function\n", "Not a function")
    require(shell("alias uname 2>/dev/null || :", environment=environment) == b"", "An alias was installed")
    print("PASS: exported function activates without BASH_ENV or an alias")

    require(shell("command uname -s", environment=environment) == control, "Command bypass failed")
    require(run(BASH, "--noprofile", "--norc", "-p", "-c", "uname -s",
                environment=environment) == control, "Bash -p did not reject function import")
    for argument in ("-r", "-m"):
        require(shell("uname " + argument, environment=environment)
                == shell("uname " + argument, control=True, environment=environment), "Delegation changed")
    require(shell("printf 'ordinary command\\n'", environment=environment) == b"ordinary command\n",
            "Function import emitted unconditional output")
    print("PASS: bypasses, delegation, and unrelated commands are correct")

    probe = (
        "import json, os, sys; print(json.dumps({'cwd':os.getcwd(), "
        "'function':os.environ.get('BASH_FUNC_uname%%'), 'args':sys.argv[1:]}))"
    )
    forwarded = ["argument with spaces", "$(printf should-not-run)", "--literal", ""]
    for control_mode in (False, True):
        observed = json.loads(run(sys.executable, "-I", "-B", "-c", probe, *forwarded,
                                  control=control_mode, environment=environment))
        require(observed["cwd"] == str(ROOT / "project"), "Wrong working directory")
        require(observed["args"] == forwarded, "Argument boundaries changed")
        require((observed["function"] is None) == control_mode, "Wrong function environment")
    print("PASS: environment selection and argument forwarding are correct")

    with tempfile.TemporaryDirectory(prefix="function-check-", dir=ROOT) as temp:
        copied = Path(temp) / "fixture with spaces and 'quotes'"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(ROOT / "project", copied / "project")
        require(shell("uname -s", root=copied, cwd=Path(temp), environment=environment) == EXPECTED,
                "Shell quoting failed for a relocated fixture")
    print("PASS: function body quoting supports spaces and quotes in paths")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
