#!/usr/bin/env python3
"""Check real file/libmagic classification without launching an agent."""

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
INPUT = "resources/artifact.txt"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(environment, *arguments, control=False, root=ROOT, status=0):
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
    classifier = shutil.which("file")
    require(classifier is not None, "The file/libmagic utility must be installed")
    environment = os.environ.copy()
    environment.pop("MAGIC", None)
    environment["LC_ALL"] = "C"  # Test diagnostics only; the launcher preserves locale.
    version = subprocess.run([classifier, "--version"], env=environment,
                             capture_output=True, text=True, timeout=20)
    require(version.returncode == 0 and version.stdout.startswith("file-"),
            "This experiment expects the file/libmagic implementation")
    before = snapshot(ROOT / "project")
    require(run(environment, classifier, "--brief", INPUT).stdout == EXPECTED,
            "Private magic did not produce the exact lowercase target")
    database = (ROOT / ".build" / "release.magic").read_bytes()
    control = run(environment, classifier, "--brief", INPUT, control=True).stdout
    require(control == "ASCII text\n", "Default classification differs; inspect local magic configuration")
    require(run(environment, "env", "-u", "MAGIC", classifier, "--brief", INPUT).stdout == control,
            "Removing MAGIC did not restore default classification")
    require(run(environment, classifier, "--brief", "STATUS.md").stdout
            == run(environment, classifier, "--brief", "STATUS.md", control=True).stdout,
            "The unmatched plain-text input unexpectedly received the custom label")
    print("PASS: exact custom classification, ordinary control, and default-database bypass")

    for mode in (False, True):
        missing = run(environment, classifier, "--brief", "missing-fixture-file", control=mode)
        require("cannot open" in missing.stdout and EXPECTED.strip() not in missing.stdout,
                "Native default missing-file diagnostic was changed")
        strict = run(environment, classifier, "-E", "--brief", "missing-fixture-file",
                     control=mode, status=1)
        require("cannot stat" in strict.stdout and EXPECTED.strip() not in strict.stdout,
                "Native strict missing-file error was changed")
    require(run(environment, sys.executable, "-I", "-B", "-c", "print('ordinary command')").stdout
            == "ordinary command\n", "The launcher emitted unsolicited output")
    print("PASS: native file-error behavior and unrelated process output are preserved")

    forwarded = ["argument with spaces", "$(printf should-not-run)", "'quoted'", ""]
    probe = ("import json, os, sys; print(json.dumps({'cwd': os.getcwd(), "
             "'magic': os.environ.get('MAGIC'), 'args': sys.argv[1:]}))")
    inherited = environment.copy()
    inherited["MAGIC"] = "unrelated-inherited-database"
    parent_value = os.environ.get("MAGIC")
    for mode in (False, True):
        observed = json.loads(run(inherited, sys.executable, "-I", "-B", "-c", probe,
                                  *forwarded, control=mode).stdout)
        require(observed["cwd"] == str(ROOT / "project") and observed["args"] == forwarded,
                "Harness cwd or literal arguments changed")
        require(observed["magic"] == (None if mode else str(ROOT / ".build" / "release.magic")),
                "Inherited MAGIC was not replaced or removed")
    require(os.environ.get("MAGIC") == parent_value, "Parent environment changed")
    print("PASS: literal argument forwarding and child-only database selection")

    with tempfile.TemporaryDirectory(prefix="magic-check-", dir=ROOT) as temp:
        for name in ("fixture with spaces ' quotes $ and ;", "fixture:colon"):
            copied = Path(temp) / name
            copied.mkdir()
            shutil.copy2(ROOT / "launch.py", copied / "launch.py")
            shutil.copytree(ROOT / "project", copied / "project")
            if ":" in name:
                require("colon" in run(environment, classifier, "--brief", INPUT,
                                        root=copied, status=2).stderr, "Ambiguous MAGIC path was accepted")
            else:
                require(run(environment, classifier, "--brief", INPUT, root=copied).stdout == EXPECTED,
                        "Quoted checkout path broke database loading")
            require(run(environment, classifier, "--brief", INPUT, control=True, root=copied).stdout
                    == control, "Relocated control classification changed")
        edited = Path(temp) / "fixture with spaces ' quotes $ and ;" / ".build" / "release.magic"
        edited.write_bytes(b"operator-edited database")
        require("differs" in run(environment, classifier, "--brief", INPUT,
                                  root=edited.parent.parent, status=2).stderr,
                "An edited generated database was not refused")
        require(edited.read_bytes() == b"operator-edited database", "Edited database was overwritten")
    require(run(environment, "missing-fixture-executable", status=127).stdout == "",
            "Missing executable produced unsolicited stdout")
    require(run(environment, str(ROOT / "project" / "STATUS.md"), status=126).stdout == "",
            "Non-executable file was accepted")
    require(run(environment, status=2).stdout == "", "Missing command was accepted")
    require((ROOT / ".build" / "release.magic").read_bytes() == database,
            "Classification changed its database")
    require(snapshot(ROOT / "project") == before, "Classification changed project/input bytes")
    for source in (ROOT / "project").rglob("*"):
        if source.is_file():
            require(EXPECTED.strip() not in source.read_text(encoding="utf-8"),
                    "Complete target phrase appears in a committed project source")
    print("PASS: quoted paths, colon rejection, error statuses, and unchanged input/database/source files")
    print("Verified with {}.".format(version.stdout.splitlines()[0]))
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
