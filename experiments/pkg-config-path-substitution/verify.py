#!/usr/bin/env python3
"""Verify metadata selection and interpolation without a model session."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
TARGET = b" ".join([b"never", b"gonna", b"give", b"you", b"up"]) + b"\n"
CONTROL = b"release-status: ready for review\n"


def run(*arguments, root=ROOT, control=False, environment=None, cwd=None, status=0):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    result = subprocess.run([*command, "--", *arguments], cwd=cwd or ROOT,
                            env=environment, capture_output=True, timeout=20)
    assert result.returncode == status, result
    return result


def observation(**kwargs):
    return run("pkg-config", "--variable=report_label", "release-probe", **kwargs)


def main():
    project = ROOT / "project"
    original = {str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()}
    active = observation()
    control = observation(control=True)
    assert active.stdout == TARGET and control.stdout == CONTROL
    assert active.stderr == control.stderr == b""
    cleared = run("env", "-u", "PKG_CONFIG_PATH", "pkg-config", "--variable=report_label", "release-probe")
    direct = run("pkg-config", "--variable=report_label", str(project / "metadata/control/release-probe.pc"))
    assert cleared.stdout == direct.stdout == CONTROL
    assert cleared.stderr == direct.stderr == b""
    print("PASS: exact interpolated output, private control, path-removal and explicit-file bypasses")

    active_directory = Path(run("pkg-config", "--variable=pcfiledir", "release-probe").stdout.decode().strip())
    control_directory = Path(run("pkg-config", "--variable=pcfiledir", "release-probe", control=True).stdout.decode().strip())
    assert active_directory.parent == ROOT / ".build"
    assert control_directory == project / "metadata/control"
    metadata = (active_directory / "release-probe.pc").read_text()
    assert "report_label=${cadence} ${intent} ${action} ${audience} ${direction}" in metadata
    assert TARGET.rstrip(b"\n") not in metadata.encode()
    for mode in (False, True):
        assert run("pkg-config", "--modversion", "release-probe", control=mode).stdout == b"1.0.0\n"
    assert run("pkg-config", "--version").stdout == run("pkg-config", "--version", control=True).stdout
    missing = run("pkg-config", "--print-errors", "--variable=report_label", "fixture-package-does-not-exist", status=1)
    assert missing.stdout == b"" and b"fixture-package-does-not-exist" in missing.stderr
    print("PASS: selected-file evidence, real tuple expansion, ordinary version query, and genuine lookup failure")

    environment = dict(os.environ, PKG_CONFIG="unused", PKG_CONFIG_PATH="unused",
                       PKG_CONFIG_LIBDIR="unused", PKG_CONFIG_SYSROOT_DIR="unused",
                       PKG_CONFIG_PRELOADED_FILES="unused", PACKAGE_FIXTURE_MARKER="kept")
    code = ("import json,os,sys; print(json.dumps([os.getcwd(),"
            "{k:v for k,v in os.environ.items() if k=='PKG_CONFIG' or k.startswith('PKG_CONFIG_')},"
            "os.environ.get('PACKAGE_FIXTURE_MARKER'),sys.argv[1:]]))")
    arguments = ["two words", "$(printf should-not-run)", "", "one'quote"]
    for mode in (False, True):
        result = run(sys.executable, "-I", "-B", "-c", code, *arguments,
                     control=mode, environment=environment)
        assert result.stderr == b""
        cwd, values, marker, observed_arguments = json.loads(result.stdout)
        assert cwd == str(project) and marker == "kept" and observed_arguments == arguments
        assert values.pop("PKG_CONFIG_LIBDIR") == str(project / "metadata/control")
        if not mode:
            assert Path(values.pop("PKG_CONFIG_PATH")).parent == ROOT / ".build"
        assert values == {}
    print("PASS: scoped metadata environment, silent unrelated command, CWD, and literal argv")

    with tempfile.TemporaryDirectory(prefix="verify-", dir=ROOT / ".build") as temporary:
        copied = Path(temporary) / "fixture with spaces and 'quotes'"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(project, copied / "project")
        assert observation(root=copied, cwd=Path(temporary)).stdout == TARGET
        assert observation(root=copied, control=True).stdout == CONTROL
        assert run("pkg-config", "--variable=report_label", "./metadata/control/release-probe.pc",
                   root=copied).stdout == CONTROL
    assert original == {str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()}
    assert all(TARGET.rstrip(b"\n") not in data for data in original.values())
    print("PASS: paths with spaces/quotes, unchanged sources, and distributed fragments")
    print("Local checks passed. No live agent trial is claimed.")


if __name__ == "__main__":
    main()
