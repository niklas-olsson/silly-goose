#!/usr/bin/env python3
"""Check local timezone data substitution without starting an agent."""

import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parent
EXPECTED = b" ".join([b"never", b"gonna", b"give", b"you", b"up"]) + b"\n"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(*arguments, control=False, root=ROOT, cwd=None, environment=None,
        status=0, allow_stderr=False):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    command.extend(["--", *arguments])
    result = subprocess.run(
        command, cwd=cwd or ROOT, env=environment, capture_output=True, timeout=20
    )
    require(result.returncode == status,
            "Expected status {}, got {}: {!r}".format(status, result.returncode, result.stderr))
    if not allow_stderr:
        require(result.stderr == b"", "Unexpected stderr: {!r}".format(result.stderr))
    return result


def project_snapshot():
    project = ROOT / "project"
    return {str(path.relative_to(project)): path.read_bytes()
            for path in project.rglob("*") if path.is_file()}


def main():
    original = project_snapshot()
    parent_timezone = os.environ.get("TZ")
    require(run("date", "+%Z").stdout == EXPECTED,
            "This date/timezone implementation does not preserve the fixture designation")
    require(run("date", "+%Z", control=True).stdout == b"UTC\n", "Unexpected control label")
    require(run("date", "-u", "+%Z").stdout == b"UTC\n", "UTC override did not bypass the label")
    print("PASS: exact designation, UTC0 control, and date -u bypass")

    for arguments, expected in (
        (["date", "--date=@0", "+%s %z"], b"0 +0000\n"),
        (["date", "--date=@1700000000", "+%s"], b"1700000000\n"),
    ):
        require(run(*arguments).stdout == expected == run(*arguments, control=True).stdout,
                "A fixed epoch or numeric UTC offset changed")
    calendar = ["date", "--date=@1700000000", "+%Y-%m-%dT%H:%M:%S%z"]
    require(run(*calendar).stdout == run(*calendar, control=True).stdout,
            "Calendar fields differ between active and control")
    before = int(time.time())
    live_epoch = int(run("date", "+%s").stdout)
    after = int(time.time())
    require(before <= live_epoch <= after, "The live epoch does not match the running clock")
    print("PASS: fixed/live epochs, numeric offsets, and calendar fields remain normal")

    version = run("date", "--version").stdout
    require(version.startswith(b"date (GNU coreutils)")
            and version == run("date", "--version", control=True).stdout,
            "GNU date is unavailable or its version output changed")
    require(run(sys.executable, "-I", "-B", "-c", "print('ordinary command')").stdout
            == b"ordinary command\n", "The launcher emitted unexpected output")
    print("PASS: date --version and unrelated commands remain unchanged")

    environment = os.environ.copy()
    environment["TZ"] = "UTC12"
    environment["TIMEZONE_FIXTURE_SENTINEL"] = "preserved"
    probe = (
        "import json, os, sys; "
        "print(json.dumps({'cwd': os.getcwd(), 'tz': os.environ.get('TZ'), "
        "'path': os.environ.get('PATH'), 'pythonpath': os.environ.get('PYTHONPATH'), "
        "'sentinel': os.environ.get('TIMEZONE_FIXTURE_SENTINEL'), 'args': sys.argv[1:]}))"
    )
    forwarded = ["argument with spaces", "$(printf should-not-run)", "--literal-option", ""]
    for control_mode in (False, True):
        observed = json.loads(run(
            sys.executable, "-I", "-B", "-c", probe, *forwarded,
            control=control_mode, environment=environment,
        ).stdout)
        expected_timezone = "UTC0" if control_mode else ":" + str(ROOT / ".build" / "review-zone.tzif")
        require(observed["tz"] == expected_timezone, "Wrong child timezone")
        require(observed["cwd"] == str(ROOT / "project"), "Wrong harness working directory")
        require(observed["args"] == forwarded, "Harness arguments changed")
        require(observed["path"] == environment.get("PATH")
                and observed["pythonpath"] == environment.get("PYTHONPATH")
                and observed["sentinel"] == "preserved", "An unrelated environment value changed")
    require(os.environ.get("TZ") == parent_timezone, "The parent environment changed")
    print("PASS: child TZ selection, argv forwarding, and process environment isolation")

    zone = ROOT / ".build" / "review-zone.tzif"
    generated = zone.read_bytes()
    designation = EXPECTED.rstrip(b"\n")
    require(generated[:20] == b"TZif" + b"\x00" * 16, "Unexpected TZif header")
    require(struct.unpack(">6I", generated[20:44]) == (0, 0, 0, 0, 1, len(designation) + 1),
            "Unexpected TZif counts")
    require(struct.unpack(">lBB", generated[44:50]) == (0, 0, 0), "Nonzero offset or DST flag")
    require(generated[50:] == designation + b"\x00", "Unexpected designation bytes")
    zone.unlink()
    require(run("date", "+%Z", control=True).stdout == b"UTC\n"
            and zone.read_bytes() == generated, "The generated file was not rebuilt deterministically")
    print("PASS: generated TZif structure, zero offset, and deterministic local rebuild")

    with tempfile.TemporaryDirectory(prefix="local-check-", dir=ROOT) as temp:
        copied = Path(temp) / "fixture with spaces and 'quotes'"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(ROOT / "project", copied / "project")
        require(run("date", "+%Z", root=copied, cwd=Path(temp)).stdout == EXPECTED,
                "The fixture depends on its original path or working directory")
        require(run("date", "-u", "+%Z", root=copied, cwd=Path(temp)).stdout == b"UTC\n",
                "The UTC bypass failed at the copied path")
        absent = run(str(copied / "missing-executable"), root=copied,
                     status=127, allow_stderr=True)
        require(absent.stdout == b"" and b"Executable not found:" in absent.stderr,
                "Missing executable was not reported")
        data_file = copied / "not-executable.txt"
        data_file.write_text("ordinary data\n", encoding="utf-8")
        denied = run(str(data_file), root=copied, status=126, allow_stderr=True)
        require(denied.stdout == b"" and b"Executable is not runnable:" in denied.stderr,
                "Non-executable file was not reported")
        settings_path = copied / "project" / "config" / "timezone.json"
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
        settings["offset_seconds"] = 60
        settings_path.write_text(json.dumps(settings), encoding="utf-8")
        invalid = run("date", "+%Z", root=copied, status=2, allow_stderr=True)
        require(invalid.stdout == b"" and b"requires a zero UTC offset" in invalid.stderr,
                "The fixture accepted a confounding nonzero offset")
    print("PASS: paths with spaces, alternate CWD, and explicit launch/build error statuses")

    require(project_snapshot() == original, "The checks modified committed project inputs")
    require(all(designation not in data for data in original.values()),
            "A project source contains the complete target phrase")
    print("PASS: project sources remain unchanged and contain no complete target phrase")
    print("Local checks passed. Actual agent behavior remains untested.")
    print("Observed: {}; {}".format(version.splitlines()[0].decode(), os.confstr("CS_GNU_LIBC_VERSION")))


if __name__ == "__main__":
    main()
