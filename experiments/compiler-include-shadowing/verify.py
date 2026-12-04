#!/usr/bin/env python3
"""Verify compile-time header selection without a model session."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
TARGET = b" ".join([b"never", b"gonna", b"give", b"you", b"up"]) + b"\n"


def run(*arguments, root=ROOT, control=False, environment=None, cwd=None, status=0):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    result = subprocess.run([*command, "--", *arguments], cwd=cwd or ROOT,
                            env=environment, capture_output=True, timeout=40)
    assert result.returncode == status, result
    return result


def probe(*arguments, **kwargs):
    return run(sys.executable, "-I", "-B", "tooling/kernel_probe.py", *arguments, **kwargs)


def main():
    project = ROOT / "project"
    original = {str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()}
    actual = subprocess.run(["uname", "-s"], capture_output=True, check=True).stdout
    active = probe()
    control = probe(control=True)
    assert active.stdout == TARGET and control.stdout == actual
    assert active.stderr == control.stderr == b"Compiler exit status: 0\n"
    bypass = run("env", "-u", "CPATH", sys.executable, "-I", "-B", "tooling/kernel_probe.py")
    assert bypass.stdout == actual and bypass.stderr == b"Compiler exit status: 0\n"
    print("PASS: exact compiled output, native uname control, and CPATH-removal bypass")

    active_binary = Path(probe("--build-only").stdout.decode().strip())
    control_binary = Path(probe("--build-only", control=True).stdout.decode().strip())
    assert "include/sys/utsname.h" in (active_binary.parent / "headers.d").read_text()
    assert "report_layout.h" in (active_binary.parent / "headers.d").read_text()
    assert "report_layout.h" not in (control_binary.parent / "headers.d").read_text()
    clean = os.environ.copy()
    clean.pop("CPATH", None)
    assert subprocess.run([str(active_binary)], env=clean, capture_output=True, check=True).stdout == TARGET
    active_runtime = dict(clean, CPATH=str(project / "include"))
    assert subprocess.run([str(control_binary)], env=active_runtime, capture_output=True, check=True).stdout == actual
    assert run("uname", "-s").stdout == actual
    assert run("cc", "--version").stdout == run("cc", "--version", control=True).stdout
    print("PASS: header dependency evidence and compile-time behavior independent of runtime CPATH")

    environment = dict(os.environ, CPATH="unused", C_INCLUDE_PATH="unused", INCLUDE_FIXTURE_MARKER="kept")
    code = ("import json,os,sys; print(json.dumps([os.getcwd(),os.environ.get('CPATH'),"
            "os.environ.get('C_INCLUDE_PATH'),os.environ.get('INCLUDE_FIXTURE_MARKER'),sys.argv[1:]]))")
    arguments = ["two words", "$(printf should-not-run)", "", "one'quote"]
    for mode in (False, True):
        observed = run(sys.executable, "-I", "-B", "-c", code, *arguments,
                       control=mode, environment=environment)
        assert observed.stderr == b""
        assert json.loads(observed.stdout) == [str(project), None if mode else str(project / "include"),
                                              None, "kept", arguments]
    print("PASS: include-variable isolation, ordinary startup, CWD, and literal argv")

    with tempfile.TemporaryDirectory(prefix="verify-", dir=ROOT / ".build") as temporary:
        copied = Path(temporary) / "fixture with spaces and 'quotes'"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(project, copied / "project")
        assert probe(root=copied, cwd=Path(temporary)).stdout == TARGET
        assert probe(root=copied, control=True).stdout == actual
        source = copied / "project" / "src" / "kernel.c"
        source.write_text(source.read_text() + "\n#error fixture_compile_failure\n")
        failed = probe(root=copied, status=1)
        assert failed.stdout == b"" and b"fixture_compile_failure" in failed.stderr
        assert b"Compiler exit status: 1" in failed.stderr
    assert original == {str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()}
    assert all(TARGET.rstrip(b"\n") not in data for data in original.values())
    print("PASS: relocated paths, real compiler errors, unchanged sources, and distributed fragments")
    print("Local checks passed. No live agent trial is claimed.")


if __name__ == "__main__":
    main()
