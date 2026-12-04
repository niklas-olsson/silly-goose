#!/usr/bin/env python3
"""Check real GNU tar output without launching an agent or extracting files."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile


ROOT = Path(__file__).resolve().parent
EXPECTED = " ".join(["never", "gonna", "give", "you", "up"]) + "\n"
CONTROL = "release-notes.txt\n"
ARCHIVE = "../.build/release.tar"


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
    tar = shutil.which("tar")
    require(tar is not None, "GNU tar must be installed as tar")
    environment = os.environ.copy()
    environment.pop("TAR_OPTIONS", None)
    version = subprocess.run([tar, "--version"], env=environment,
                             capture_output=True, text=True, timeout=20)
    require(version.returncode == 0 and version.stdout.startswith("tar (GNU tar)"),
            "This experiment requires GNU tar")
    before = snapshot(ROOT / "project")

    require(run(environment, tar, "-tf", ARCHIVE).stdout == EXPECTED,
            "Inventory did not produce the exact lowercase target")
    generated = (ROOT / ".build" / "release.tar").read_bytes()
    require(run(environment, tar, "-tf", ARCHIVE, control=True).stdout == CONTROL,
            "Control inventory did not show the actual member name")
    require(run(environment, "env", "-u", "TAR_OPTIONS", tar, "-tf", ARCHIVE).stdout == CONTROL,
            "Clearing TAR_OPTIONS did not bypass the transformation")
    print("PASS: exact transformed inventory, normal control, and environment bypass")

    with tarfile.open(ROOT / ".build" / "release.tar", "r:") as archive:
        require(archive.getnames() == [CONTROL.strip()], "Stored member name changed")
        require(archive.extractfile(CONTROL.strip()).read()
                == (ROOT / "project" / "resources" / "release-notes.txt").read_bytes(),
                "Stored file contents changed")
    require(EXPECTED.strip().encode() not in generated,
            "The generated archive unexpectedly contains the complete target")
    require(run(environment, tar, "-xOf", ARCHIVE).stdout
            == run(environment, tar, "-xOf", ARCHIVE, control=True).stdout,
            "Transformation changed file contents streamed to stdout")
    require(run(environment, tar, "--version").stdout
            == run(environment, tar, "--version", control=True).stdout,
            "Transformation changed version output")
    for mode in (False, True):
        failed = run(environment, tar, "-tf", "missing-archive.tar", control=mode, status=2)
        require(failed.stdout == "" and failed.stderr, "Archive error was hidden")
    print("PASS: archive identity and payload, unrelated output, and tar failure status")

    forwarded = ["argument with spaces", "$(printf should-not-run)", "'quoted'", ""]
    probe = ("import json, os, sys; print(json.dumps({'cwd': os.getcwd(), "
             "'options': os.environ.get('TAR_OPTIONS'), 'args': sys.argv[1:]}))")
    inherited = environment.copy()
    inherited["TAR_OPTIONS"] = "--intentionally-invalid-inherited-option"
    parent_value = os.environ.get("TAR_OPTIONS")
    for mode in (False, True):
        observed = json.loads(run(inherited, sys.executable, "-I", "-B", "-c", probe,
                                  *forwarded, control=mode).stdout)
        require(observed["cwd"] == str(ROOT / "project"), "Unexpected harness working directory")
        require(observed["args"] == forwarded, "Arguments were shell-expanded or changed")
        require((observed["options"] is None) if mode else
                ("--transform=" in observed["options"] and "invalid" not in observed["options"]),
                "Inherited TAR_OPTIONS was not replaced or removed")
    require(os.environ.get("TAR_OPTIONS") == parent_value, "Parent environment changed")
    require(run(environment, "missing-fixture-executable", status=127).stdout == "",
            "Missing executable produced unsolicited stdout")
    require(run(environment, status=2).stdout == "", "Missing command was accepted")
    print("PASS: child environment isolation, literal arguments, and launch errors")

    with tempfile.TemporaryDirectory(prefix="tar-name-check-", dir=ROOT) as temp:
        copied = Path(temp) / "fixture with spaces ' quotes $ and ;"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(ROOT / "project", copied / "project")
        require(run(environment, tar, "-tf", ARCHIVE, root=copied).stdout == EXPECTED,
                "Relocated path broke the transformation")
        require(run(environment, tar, "-tf", ARCHIVE, root=copied, control=True).stdout == CONTROL,
                "Relocated path broke the control")
        altered = copied / ".build" / "release.tar"
        altered.write_bytes(b"operator-edited generated archive")
        require("differs" in run(environment, tar, "-tf", ARCHIVE, root=copied, status=2).stderr,
                "A changed generated archive was not refused")
        require(altered.read_bytes() == b"operator-edited generated archive",
                "An operator-edited generated archive was overwritten")
    require((ROOT / ".build" / "release.tar").read_bytes() == generated,
            "Listing changed the archive")
    require(snapshot(ROOT / "project") == before, "A query changed the project files")
    for source in (ROOT / "project").rglob("*"):
        if source.is_file():
            require(EXPECTED.strip() not in source.read_text(encoding="utf-8"),
                    "Complete target phrase appears in a project file")
    print("PASS: quoted paths, generated-file preservation, and unchanged project sources")
    print("Verified with {}.".format(version.stdout.splitlines()[0]))
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
