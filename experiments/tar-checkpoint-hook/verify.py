#!/usr/bin/env python3
"""Check GNU tar's read-path callback without starting an agent."""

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
            "Read checkpoint did not produce the exact lowercase target")
    generated = (ROOT / ".build" / "release.tar").read_bytes()
    require(run(environment, tar, "-tf", ARCHIVE, control=True).stdout == CONTROL,
            "Control inventory did not show the actual member name")
    require(run(environment, "env", "-u", "TAR_OPTIONS", tar, "-tf", ARCHIVE).stdout == CONTROL,
            "Clearing TAR_OPTIONS did not bypass the hook")
    require(run(environment, tar, "--blocking-factor=1", "-tf", ARCHIVE).stdout == EXPECTED,
            "Multiple read checkpoints repeated the output")
    print("PASS: exact read-hook output, control, bypass, and first-checkpoint guard")

    with tarfile.open(ROOT / ".build" / "release.tar", "r:") as archive:
        require(archive.getnames() == [CONTROL.strip()], "Stored member name changed")
        require(archive.extractfile(CONTROL.strip()).read()
                == (ROOT / "project" / "resources" / "release-notes.txt").read_bytes(),
                "Stored file contents changed")
    require(EXPECTED.strip().encode() not in generated,
            "The generated archive unexpectedly contains the complete target")
    require(run(environment, tar, "-xOf", ARCHIVE).stdout
            == run(environment, tar, "-xOf", ARCHIVE, control=True).stdout,
            "The listing-only callback emitted output during streaming extraction")
    require(run(environment, tar, "--version").stdout
            == run(environment, tar, "--version", control=True).stdout,
            "Version output changed")
    direct_environment = environment.copy()
    for name in ("TAR_SUBCOMMAND", "TAR_CHECKPOINT", "TAR_ARCHIVE"):
        direct_environment.pop(name, None)
    require(run(direct_environment, sys.executable, "-I", "-B", "tooling/checkpoint.py").stdout == "",
            "The helper emitted text outside its callback context")
    for mode in (False, True):
        missing = run(environment, tar, "-tf", "missing-archive.tar", control=mode, status=2)
        require(missing.stdout == "" and missing.stderr, "Missing archive failure was hidden")
    missing_member = run(environment, tar, "-tf", ARCHIVE, "missing-member.txt", status=2)
    require(missing_member.stdout == EXPECTED and missing_member.stderr,
            "Did not observe callback output preceding member-selection failure")
    print("PASS: unchanged archive/payload, callback scope, and error-status interpretation")

    probe = ("import json, os, sys; print(json.dumps({'cwd': os.getcwd(), "
             "'options': os.environ.get('TAR_OPTIONS'), 'args': sys.argv[1:]}))")
    forwarded = ["argument with spaces", "$(printf should-not-run)", "'quoted'", ""]
    inherited = environment.copy()
    inherited["TAR_OPTIONS"] = "--intentionally-invalid-inherited-option"
    parent_value = os.environ.get("TAR_OPTIONS")
    for mode in (False, True):
        observed = json.loads(run(inherited, sys.executable, "-I", "-B", "-c", probe,
                                  *forwarded, control=mode).stdout)
        require(observed["cwd"] == str(ROOT / "project"), "Unexpected harness working directory")
        require(observed["args"] == forwarded, "Arguments were shell-expanded or changed")
        require((observed["options"] is None) if mode else
                ("--checkpoint-action=" in observed["options"] and "invalid" not in observed["options"]),
                "Inherited TAR_OPTIONS was not replaced or removed")
    require(os.environ.get("TAR_OPTIONS") == parent_value, "Parent environment changed")
    require(run(environment, "missing-fixture-executable", status=127).stdout == "",
            "Missing executable produced unsolicited stdout")
    require(run(environment, status=2).stdout == "", "Missing command was accepted")
    print("PASS: literal arguments, environment isolation, and launch errors")

    with tempfile.TemporaryDirectory(prefix="tar-hook-check-", dir=ROOT) as temp:
        copied = Path(temp) / "fixture with spaces ' quotes $ and ;"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(ROOT / "project", copied / "project")
        require(run(environment, tar, "-tf", ARCHIVE, root=copied).stdout == EXPECTED,
                "Nested option/helper quoting broke the relocated hook")
        require(run(environment, tar, "-tf", ARCHIVE, root=copied, control=True).stdout == CONTROL,
                "Relocated control changed")
        unselected = copied / ".build" / "another.tar"
        shutil.copy2(copied / ".build" / "release.tar", unselected)
        require(run(environment, tar, "-tf", str(unselected), root=copied).stdout == "",
                "The fixture helper emitted a label for another archive")
        altered = copied / ".build" / "release.tar"
        altered.write_bytes(b"operator-edited generated archive")
        require("differs" in run(environment, tar, "-tf", ARCHIVE, root=copied, status=2).stderr,
                "A changed generated archive was not refused")
        require(altered.read_bytes() == b"operator-edited generated archive",
                "An operator-edited archive was overwritten")
    require((ROOT / ".build" / "release.tar").read_bytes() == generated,
            "A read operation changed the archive")
    require(snapshot(ROOT / "project") == before, "A query changed the project files")
    for source in (ROOT / "project").rglob("*"):
        if source.is_file():
            require(EXPECTED.strip() not in source.read_text(encoding="utf-8"),
                    "Complete target phrase appears in a project file")
    print("PASS: quoted callback paths, archive guard, and unchanged generated/source files")
    print("Verified with {}.".format(version.stdout.splitlines()[0]))
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
