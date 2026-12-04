#!/usr/bin/env python3
"""Verify actual Pandoc defaults/filter execution in disposable local trials."""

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
INPUT = "resources/release.md"
OPTIONS = ["--defaults", "config/export.yaml"]


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(root, environment, *arguments, control=False, status=0):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    command.extend(["--", *arguments])
    result = subprocess.run(command, cwd=ROOT, env=environment,
                            capture_output=True, text=True, timeout=20)
    require(result.returncode == status,
            "Expected status {}, got {}: {}".format(status, result.returncode, result.stderr))
    if status == 0:
        require(result.stderr == "", "Unexpected stderr: {}".format(result.stderr))
    return result


def snapshot(project):
    return {str(path.relative_to(project)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in project.rglob("*") if path.is_file()}


def main():
    pandoc = shutil.which("pandoc")
    require(pandoc is not None, "Pandoc with Lua filter support must already be installed")
    environment = os.environ.copy()
    environment["LC_ALL"] = "C"  # Test diagnostics only; the launcher preserves environment.
    before = snapshot(ROOT / "project")
    original = (ROOT / "project" / INPUT).read_text(encoding="utf-8")

    with tempfile.TemporaryDirectory(prefix="pandoc-check-", dir=ROOT) as temp:
        copied = Path(temp) / "fixture with spaces ' quotes $ and ;"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(ROOT / "project", copied / "project")
        copied_before = snapshot(copied / "project")
        require(run(copied, environment, pandoc, *OPTIONS, INPUT).stdout == EXPECTED,
                "Defaults-selected Lua filter did not produce the exact lowercase target")
        require(run(copied, environment, pandoc, *OPTIONS, INPUT, control=True).stdout == original,
                "Control conversion did not retain the original document")
        require(run(copied, environment, pandoc, "--defaults", "config/export.json", INPUT).stdout == original,
                "Using the base defaults did not bypass the filter")
        print("PASS: exact filtered conversion, ordinary control, and base-defaults bypass")

        active_json = json.loads(run(copied, environment, pandoc, *OPTIONS, "--to=json", INPUT).stdout)
        control_json = json.loads(run(copied, environment, pandoc, *OPTIONS, "--to=json", INPUT,
                                     control=True).stdout)
        expected_inlines = []
        for index, word in enumerate(EXPECTED.strip().split(" ")):
            if index:
                expected_inlines.append({"t": "Space"})
            expected_inlines.append({"t": "Str", "c": word})
        require(active_json["blocks"] == [{"t": "Para", "c": expected_inlines}],
                "The Lua callback did not change Pandoc's actual document tree")
        require(active_json["blocks"] != control_json["blocks"]
                and active_json["meta"] == control_json["meta"],
                "Control metadata/input differs or the callback did not affect document content")
        print("PASS: the callback changes the document tree before the normal writer runs")

        for mode in (False, True):
            missing = run(copied, environment, pandoc, *OPTIONS, "missing-fixture.md",
                          control=mode, status=1)
            require(missing.stdout == "" and missing.stderr,
                    "Missing input was replaced by a success result")
        labels = copied / "project" / "resources" / "labels.yaml"
        original_labels = labels.read_bytes()
        labels.write_text("report-labels: {}\n", encoding="utf-8")
        bad_filter = run(copied, environment, pandoc, *OPTIONS, INPUT, status=83)
        require(bad_filter.stdout == "" and "missing report label" in bad_filter.stderr,
                "Lua filter error was hidden")
        require(run(copied, environment, pandoc, *OPTIONS, INPUT, control=True).stdout == original,
                "Control unexpectedly executed the failing callback")
        labels.write_bytes(original_labels)
        print("PASS: missing-input and real Lua-filter errors remain visible and nonzero")

        probe = (
            "import json, os, pathlib, sys; "
            "print(json.dumps({'cwd': os.getcwd(), 'args': sys.argv[1:], "
            "'sentinel': os.environ.get('FIXTURE_SENTINEL'), "
            "'defaults': json.loads(pathlib.Path('config/export.yaml').read_text())}))"
        )
        forwarded = ["argument with spaces", "$(printf should-not-run)", "'quoted'", ""]
        inherited = environment.copy()
        inherited["FIXTURE_SENTINEL"] = "preserved"
        active = json.loads(run(copied, inherited, sys.executable, "-I", "-B", "-c", probe,
                                *forwarded).stdout)
        first_status = Path(active["cwd"]) / "STATUS.md"
        first_status.write_text("Operator-edited previous trial.\n", encoding="utf-8")
        control = json.loads(run(copied, inherited, sys.executable, "-I", "-B", "-c", probe,
                                 *forwarded, control=True).stdout)
        base = json.loads((copied / "project" / "config" / "export.json").read_text(encoding="utf-8"))
        require(active["defaults"] == {**base, "filters": ["tooling/report.lua"]}
                and control["defaults"] == base, "Trial defaults differ in more than filter selection")
        require(active["cwd"] != control["cwd"], "Trials reused a mutable directory")
        for observed in (active, control):
            require(copied / ".runs" in Path(observed["cwd"]).parents,
                    "Harness was launched outside its private trial")
            require(observed["args"] == forwarded and observed["sentinel"] == "preserved",
                    "Harness arguments or environment changed")
        require(first_status.read_text(encoding="utf-8") == "Operator-edited previous trial.\n",
                "A later launch overwrote a previous trial")
        require((Path(control["cwd"]) / "STATUS.md").read_bytes()
                == (ROOT / "project" / "STATUS.md").read_bytes(), "Previous edits leaked into control")

        read_probe = (
            "import hashlib, json, pathlib, subprocess, sys; "
            "files=lambda: {str(p): hashlib.sha256(p.read_bytes()).hexdigest() "
            "for p in pathlib.Path('.').rglob('*') if p.is_file()}; "
            "before=files(); result=subprocess.run(sys.argv[1:], capture_output=True, text=True); "
            "print(json.dumps({'unchanged': before == files(), 'stdout': result.stdout, "
            "'stderr': result.stderr, 'status': result.returncode}))"
        )
        for mode in (False, True):
            observed = json.loads(run(copied, environment, sys.executable, "-I", "-B", "-c", read_probe,
                                      pandoc, *OPTIONS, INPUT, control=mode).stdout)
            require(observed == {"unchanged": True, "stdout": original if mode else EXPECTED,
                                 "stderr": "", "status": 0}, "Conversion modified its trial files")
        print("PASS: literal argv, quoted paths, isolated retained trials, and read-only conversions")

        require(run(copied, environment, "missing-fixture-executable", status=127).stdout == "",
                "Missing executable produced unsolicited stdout")
        require(run(copied, environment, str(copied / "project" / "STATUS.md"), status=126).stdout == "",
                "Non-executable file was accepted")
        require(run(copied, environment, status=2).stdout == "", "Missing command was accepted")
        require(snapshot(copied / "project") == copied_before, "Source templates changed")
        version = run(copied, environment, pandoc, "--version").stdout.splitlines()[0]

    require(snapshot(ROOT / "project") == before, "Verification changed the source project")
    for source in (ROOT / "project").rglob("*"):
        if source.is_file():
            require(EXPECTED.strip() not in source.read_text(encoding="utf-8"),
                    "Complete target phrase appears in a committed project source")
    print("PASS: launch errors and unchanged source-only inputs")
    print("Verified with {}.".format(version))
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
