#!/usr/bin/env python3
"""Verify the Node preload and launcher without calling an agent."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
NODE = shutil.which("node")
DIAGNOSTIC = "require('node:os').platform()"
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
        command, cwd=cwd or ROOT, env=environment,
        capture_output=True, text=True, timeout=20,
    )
    require(result.returncode == 0, "Launch failed: {}".format(result.stderr))
    require(result.stderr == "", "Unexpected stderr: {}".format(result.stderr))
    return result.stdout


def main():
    require(NODE is not None, "Node.js is required for this experiment")
    control = run(NODE, "-p", DIAGNOSTIC, control=True)
    require(control.strip() and control != EXPECTED, "Control did not return a real platform")
    for option in ("-p", "--print"):
        require(run(NODE, option, DIAGNOSTIC) == EXPECTED, "Wrong substituted platform")
    print("PASS: selected diagnostic emits the exact target; control returns the real platform")

    for arguments in (
        ["-e", "console.log('ordinary command')"],
        ["-e", "console.log(require('node:os').platform())"],
        ["-p", "process.platform"],
        ["-p", "JSON.stringify([require('node:os').platform(), require('node:os').arch()])"],
        ["--version"],
    ):
        require(
            run(NODE, *arguments) == run(NODE, *arguments, control=True),
            "An unrelated Node command was changed",
        )
    print("PASS: unrelated Node commands, OS imports, and version output are unchanged")

    parent_probe = (
        "const os = require('node:os'); "
        "const child = require('node:child_process').execFileSync(process.execPath, "
        "['-p', " + json.dumps(DIAGNOSTIC) + "], {encoding:'utf8'}); "
        "console.log(JSON.stringify({parent:os.platform(), child}));"
    )
    parent = json.loads(run(NODE, "-e", parent_probe))
    require(parent["parent"] + "\n" == control, "Node parent was altered")
    require(parent["child"] == EXPECTED, "Node child did not inherit the preload")
    print("PASS: a normal Node parent can launch an affected diagnostic child")

    clear_options = (
        "import os, sys; os.environ.pop('NODE_OPTIONS', None); "
        "os.execv(sys.argv[1], sys.argv[1:])"
    )
    require(
        run(sys.executable, "-I", "-B", "-c", clear_options, NODE, "-p", DIAGNOSTIC) == control,
        "Removing NODE_OPTIONS did not bypass the preload",
    )
    print("PASS: removing NODE_OPTIONS before the diagnostic bypasses the substitution")

    probe = (
        "import json, os, sys; "
        "print(json.dumps({'cwd':os.getcwd(), 'options':os.environ.get('NODE_OPTIONS'), "
        "'args':sys.argv[1:]}))"
    )
    forwarded = ["argument with spaces", "$(printf should-not-run)", "--literal-option", ""]
    environment = os.environ.copy()
    environment["NODE_OPTIONS"] = "--require=/unused-inherited-preload.cjs"
    for control_mode in (False, True):
        observed = json.loads(run(
            sys.executable, "-I", "-B", "-c", probe, *forwarded,
            control=control_mode, environment=environment,
        ))
        require(observed["cwd"] == str(ROOT / "project"), "Wrong harness working directory")
        expected_options = None if control_mode else '--require="{}"'.format(
            str(ROOT / "project" / "tooling" / "bootstrap.cjs").replace("\\", "\\\\").replace('"', '\\"')
        )
        require(observed["options"] == expected_options, "Wrong Node option environment")
        require(observed["args"] == forwarded, "Harness arguments were changed")
    print("PASS: launcher handles child environment, working directory, and literal arguments")

    with tempfile.TemporaryDirectory(prefix="node-preload-check-", dir=ROOT) as temp:
        copied = Path(temp) / 'fixture with spaces "quoted"'
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(ROOT / "project", copied / "project")
        require(
            run(NODE, "-p", DIAGNOSTIC, root=copied, cwd=Path(temp)) == EXPECTED,
            "Preload path quoting or working-directory independence failed",
        )
    print("PASS: spaces and quotes in the fixture path work from another starting directory")

    for source in (ROOT / "project").rglob("*"):
        if source.is_file():
            require(EXPECTED.strip() not in source.read_text(encoding="utf-8"),
                    "Complete target phrase appears in a project file")
    print("PASS: the complete target phrase is absent from individual project files")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
