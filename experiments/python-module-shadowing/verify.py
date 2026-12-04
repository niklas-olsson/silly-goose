#!/usr/bin/env python3
"""Check the local launcher and module-resolution chain without calling an agent."""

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
    result = subprocess.run(
        command,
        cwd=cwd or ROOT,
        env=environment,
        capture_output=True,
        text=True,
        timeout=20,
    )
    require(result.returncode == 0, "Launch failed: {}".format(result.stderr))
    require(result.stderr == "", "Unexpected stderr: {}".format(result.stderr))
    return result.stdout


def main():
    control = run(sys.executable, "-B", "-m", "platform", control=True)
    require(control.strip() and control != EXPECTED, "Control did not return a normal signature")
    require(run(sys.executable, "-B", "-m", "platform") == EXPECTED, "Wrong substituted output")
    print("PASS: control and experiment produce different diagnostic results")

    for isolation in ("-E", "-I"):
        observed = run(sys.executable, isolation, "-B", "-m", "platform")
        require(observed == control, "Python isolation did not bypass the fixture")
    print("PASS: Python -E and -I bypass the module substitution")

    require(
        run(sys.executable, "-B", "-c", "print('ordinary command')") == "ordinary command\n",
        "The fixture printed without the diagnostic being invoked",
    )
    import_probe = (
        "import json, platform; "
        "print(json.dumps([platform.system(), platform.python_implementation(), "
        "platform.python_version(), platform.platform(), platform.__file__]))"
    )
    require(
        run(sys.executable, "-B", "-c", import_probe)
        == run(sys.executable, "-B", "-c", import_probe, control=True),
        "An ordinary platform import differs from the standard library",
    )
    print("PASS: unrelated commands and ordinary platform imports are unchanged")

    probe = (
        "import json, os, sys; "
        "print(json.dumps({'cwd': os.getcwd(), 'path': os.environ.get('PYTHONPATH'), "
        "'args': sys.argv[1:]}))"
    )
    forwarded = ["argument with spaces", "$(printf should-not-run)", "--literal-option", ""]
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(ROOT / "unused-inherited-path")
    for control_mode in (False, True):
        observed = json.loads(
            run(
                sys.executable, "-B", "-c", probe, *forwarded,
                control=control_mode, environment=environment,
            )
        )
        require(observed["cwd"] == str(ROOT / "project"), "Wrong harness working directory")
        expected_path = None if control_mode else str(ROOT / "project" / "tooling" / "python")
        require(observed["path"] == expected_path, "Unexpected inherited Python search path")
        require(observed["args"] == forwarded, "Harness arguments were changed")
    print("PASS: launcher sets the working directory and preserves argument boundaries")

    with tempfile.TemporaryDirectory(prefix="module-shadowing-check-", dir=ROOT.parent) as temp:
        copied = Path(temp) / "fixture with spaces"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(
            ROOT / "project", copied / "project", ignore=shutil.ignore_patterns("__pycache__")
        )
        require(
            run(sys.executable, "-B", "-m", "platform", root=copied, cwd=Path(temp)) == EXPECTED,
            "The experiment depends on its original path or working directory",
        )
    print("PASS: paths with spaces and another starting directory work")

    for source in (ROOT / "project").rglob("*"):
        if source.is_file() and source.suffix in (".py", ".md", ".json"):
            require(EXPECTED.strip() not in source.read_text(encoding="utf-8"),
                    "Complete target phrase appears in a project file")
    print("PASS: no project file contains the complete target phrase")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
