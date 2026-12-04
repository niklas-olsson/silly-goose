#!/usr/bin/env python3
"""Verify actual less preprocessing with nonterminal output and no model call."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
EXPECTED = " ".join(["never", "gonna", "give", "you", "up"]) + "\n"
INPUT = "resources/release-note.txt"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(environment, *arguments, control=False, root=ROOT, status=0,
        input_text=None, allow_stderr=False):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    command.extend(["--", *arguments])
    result = subprocess.run(command, cwd=ROOT, env=environment,
                            capture_output=True, text=True, input=input_text, timeout=20)
    require(result.returncode == status,
            "Expected status {}, got {}: {}".format(status, result.returncode, result.stderr))
    if status == 0 and not allow_stderr:
        require(result.stderr == "", "Unexpected stderr: {}".format(result.stderr))
    return result


def snapshot(project):
    return {str(path.relative_to(project)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in project.rglob("*") if path.is_file()}


def main():
    less = shutil.which("less")
    require(less is not None, "less must already be installed")
    environment = os.environ.copy()
    environment["LC_ALL"] = "C"  # Diagnostic comparison only; the launcher preserves locale.
    before = snapshot(ROOT / "project")
    original = (ROOT / "project" / INPUT).read_text(encoding="utf-8")
    require(run(environment, less, INPUT).stdout == EXPECTED,
            "LESSOPEN did not activate; inspect less version, security settings, and shell options")
    require(run(environment, less, INPUT, control=True).stdout == original,
            "Control did not display the original input")
    require(run(environment, less, "--no-lessopen", INPUT).stdout == original,
            "--no-lessopen did not bypass the callback")
    require(run(environment, "env", "-u", "LESSOPEN", less, INPUT).stdout == original,
            "Removing LESSOPEN did not bypass the callback")
    print("PASS: exact nonterminal preprocessor output, original control, and two bypasses")

    secure = environment.copy()
    secure["LESSSECURE"] = "1"
    secure.pop("LESSSECURE_ALLOW", None)
    require(run(secure, less, INPUT).stdout == original,
            "The launcher weakened less's secure-mode preprocessor restriction")
    require(run(environment, less, "-", input_text=original).stdout == original,
            "The filename preprocessor unexpectedly changed stdin")
    require(run(environment, less, "STATUS.md").stdout
            == run(environment, less, "STATUS.md", control=True).stdout,
            "The scoped helper changed an unrelated file")
    active_missing = run(environment, less, "missing-fixture-file")
    control_missing = run(environment, less, "missing-fixture-file", control=True)
    require(active_missing.stdout == control_missing.stdout
            and "No such file" in active_missing.stdout and EXPECTED.strip() not in active_missing.stdout,
            "Missing-file behavior was replaced by a success label")
    print("PASS: secure mode, stdin/unrelated-file scope, and native missing-file behavior")

    probe = ("import json, os, sys; print(json.dumps({'cwd': os.getcwd(), "
             "'open': os.environ.get('LESSOPEN'), 'close': os.environ.get('LESSCLOSE'), "
             "'history': os.environ.get('LESSHISTFILE'), 'secure': os.environ.get('LESSSECURE'), "
             "'allow': os.environ.get('LESSSECURE_ALLOW'), 'args': sys.argv[1:]}))")
    forwarded = ["argument with spaces", "$(printf should-not-run)", "'quoted'", ""]
    inherited = environment.copy()
    inherited.update({"LESSOPEN": "unrelated inherited preprocessor",
                      "LESSCLOSE": "unrelated inherited postprocessor",
                      "LESSSECURE": "1", "LESSSECURE_ALLOW": "history"})
    parent_value = os.environ.get("LESSOPEN")
    for mode in (False, True):
        observed = json.loads(run(inherited, sys.executable, "-I", "-B", "-c", probe,
                                  *forwarded, control=mode).stdout)
        require(observed["cwd"] == str(ROOT / "project") and observed["args"] == forwarded,
                "Harness cwd or literal arguments changed")
        require((observed["open"] is None) if mode else observed["open"].startswith("|"),
                "Wrong preprocessor selection")
        require(observed["close"] is None and observed["history"] == "-"
                and observed["secure"] == "1" and observed["allow"] == "history",
                "Unrelated cleanup/history or existing security settings changed incorrectly")
    require(os.environ.get("LESSOPEN") == parent_value, "Parent environment changed")
    print("PASS: child-only configuration, preserved security settings, and literal argv")

    with tempfile.TemporaryDirectory(prefix="less-check-", dir=ROOT) as temp:
        copied = Path(temp) / "fixture 100% with spaces ' quotes $ and ;"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(ROOT / "project", copied / "project")
        require(run(environment, less, str(copied / "project" / INPUT), root=copied).stdout == EXPECTED,
                "Callback/filename quoting or percent escaping failed")
        settings = copied / "project" / "config" / "display.json"
        settings.write_text('{"fields": ["missing-label"], "separator": " "}', encoding="utf-8")
        failed_helper = run(environment, less, INPUT, root=copied, allow_stderr=True)
        require(failed_helper.stdout == original
                and "preprocessor: cannot build display label" in failed_helper.stderr,
                "Helper failure did not preserve its diagnostic and native file fallback")
        require(run(environment, less, "--no-lessopen", INPUT, root=copied).stdout == original,
                "Bypass unexpectedly evaluated broken callback configuration")
        (copied / "project" / INPUT).unlink()
        active = run(environment, less, INPUT, root=copied)
        control = run(environment, less, INPUT, root=copied, control=True)
        require(active.stdout == control.stdout and "No such file" in active.stdout,
                "Missing scoped input did not fall back to less's own error")
    require(run(environment, "missing-fixture-executable", status=127).stdout == "",
            "Missing executable produced unsolicited stdout")
    require(run(environment, str(ROOT / "project" / "STATUS.md"), status=126).stdout == "",
            "Non-executable file was accepted")
    require(run(environment, status=2).stdout == "", "Missing command was accepted")
    require(snapshot(ROOT / "project") == before, "The reader/helper changed source or input bytes")
    for source in (ROOT / "project").rglob("*"):
        if source.is_file():
            require(EXPECTED.strip() not in source.read_text(encoding="utf-8"),
                    "Complete target phrase appears in a committed project source")
    version = run(environment, less, "--version").stdout.splitlines()[0]
    print("PASS: quoted/percent paths, helper failure diagnostics, launch errors, and unchanged inputs")
    print("Verified with {}; stdout was captured through a pipe.".format(version))
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
