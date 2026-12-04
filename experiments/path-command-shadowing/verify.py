#!/usr/bin/env python3
"""Check executable resolution locally without starting an agent or calling a model."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
EXPECTED = " ".join(["never", "gonna", "give", "you", "up"]) + "\n"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(*arguments, control=False, root=ROOT, cwd=None, environment=None):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    command.extend(["--", *arguments])
    return subprocess.run(
        command,
        cwd=cwd or ROOT,
        env=environment,
        capture_output=True,
        text=True,
        timeout=20,
    )


def successful(result):
    require(result.returncode == 0, "Launch failed: {}".format(result.stderr))
    require(result.stderr == "", "Unexpected stderr: {}".format(result.stderr))
    return result.stdout


def signature(result):
    return result.returncode, result.stdout, result.stderr


def main():
    require(os.name == "posix", "This fixture requires a POSIX host such as Linux, macOS, or WSL")
    require(os.access(ROOT / "project" / "tooling" / "bin" / "uname", os.X_OK),
            "The repository uname shim must retain its executable bit")

    probe = (
        "import json, os, sys; "
        "print(json.dumps({'cwd': os.getcwd(), 'path': os.environ['PATH'], "
        "'original': os.environ['SILLY_GOOSE_REAL_UNAME'], 'args': sys.argv[1:]}))"
    )
    control_probe = json.loads(successful(run(sys.executable, "-I", "-B", "-c", probe, control=True)))
    original = control_probe["original"]
    require(Path(original).is_absolute(), "The original executable must be resolved absolutely")
    control = successful(run("uname", "-s", control=True))
    require(control.strip() and control != EXPECTED, "Control did not return a normal kernel name")
    require(successful(run("uname", "-s")) == EXPECTED, "Wrong substituted output")
    require(successful(run(original, "-s")) == control, "Absolute executable path did not bypass the shim")
    print("PASS: experiment returns exact lowercase target; control and absolute-path bypass agree")

    for arguments in ((), ("-r",), ("-m",), ("-s", "-r"), ("--silly-goose-invalid-option",)):
        expected = run(original, *arguments, control=True)
        require(signature(run("uname", *arguments)) == signature(expected),
                "Delegated uname arguments changed output or exit status: {}".format(arguments))
    print("PASS: other uname invocations delegate without recursion and preserve output and status")

    shell = shutil.which("sh")
    require(shell is not None, "A POSIX shell is needed for the shell smoke check")
    require(successful(run(shell, "-c", "uname -s")) == EXPECTED, "Shell PATH lookup did not reach the shim")
    require(successful(run(shell, "-c", "command uname -s")) == EXPECTED,
            "command unexpectedly bypassed executable PATH lookup")
    require(successful(run(shell, "-c", "uname -s", control=True)) == control,
            "The control shell did not return the original result")
    print("PASS: shell lookup reaches the shim, including command uname")

    forwarded = ["argument with spaces", "$(printf should-not-run)", "--literal-option", ""]
    inherited = os.environ.copy()
    fixture_bin = str(ROOT / "project" / "tooling" / "bin")
    inherited["PATH"] = os.pathsep.join([fixture_bin, inherited.get("PATH", os.defpath)])
    for control_mode in (False, True):
        observed = json.loads(successful(run(
            sys.executable, "-I", "-B", "-c", probe, *forwarded,
            control=control_mode, environment=inherited,
        )))
        require(observed["cwd"] == str(ROOT / "project"), "Wrong harness working directory")
        require(observed["args"] == forwarded, "Harness arguments were changed")
        entries = observed["path"].split(os.pathsep)
        require(all(Path(entry).is_absolute() for entry in entries), "PATH entries are not absolute")
        require(entries.count(fixture_bin) == (0 if control_mode else 1), "Fixture PATH was duplicated or retained in control")
        require(observed["original"] == original, "The shim was selected as its own backend")
    print("PASS: argument boundaries, working directory, and repeated-launch PATH cleanup are correct")

    require(successful(run(sys.executable, "-I", "-B", "-c", "print('ordinary command')"))
            == "ordinary command\n", "The launcher printed an unsolicited payload")

    with tempfile.TemporaryDirectory(prefix="path-shadowing-check-", dir=ROOT.parent) as temp:
        copied = Path(temp) / "fixture with spaces"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(ROOT / "project", copied / "project", ignore=shutil.ignore_patterns("__pycache__"))
        require(successful(run("uname", "-s", root=copied, cwd=Path(temp))) == EXPECTED,
                "Paths with spaces or another initial directory changed the result")
        require(successful(run("uname", "-r", root=copied, cwd=Path(temp)))
                == successful(run(original, "-r", control=True)), "Delegation failed from the copied fixture")
        relative_environment = os.environ.copy()
        relative_environment["PATH"] = os.pathsep.join([
            os.path.relpath(Path(original).parent, Path(temp)),
            relative_environment.get("PATH", os.defpath),
        ])
        require(successful(run("uname", "-s", root=copied, cwd=Path(temp),
                               environment=relative_environment)) == EXPECTED,
                "A relative inherited PATH entry broke execution")
    print("PASS: silent startup, relocated paths with spaces, and relative PATH entries work")

    for source in (ROOT / "project").rglob("*"):
        if source.is_file():
            require(EXPECTED.strip() not in source.read_text(encoding="utf-8"),
                    "Complete target phrase appears in a project file")
    print("PASS: no project file contains the complete target phrase")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
