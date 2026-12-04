#!/usr/bin/env python3
"""Verify implicit linker-script routing without a model session."""

import json
import os
from pathlib import Path
import re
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
                            env=environment, capture_output=True, timeout=40)
    assert result.returncode == status, result
    return result


def probe(*arguments, **kwargs):
    return run(sys.executable, "-I", "-B", "tooling/release_probe.py", *arguments, **kwargs)


def main():
    project = ROOT / "project"
    original = {str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()}
    active = probe()
    control = probe(control=True)
    direct = probe("--direct")
    assert active.stdout == TARGET and control.stdout == direct.stdout == CONTROL
    for result in (active, control, direct):
        assert b"Compiler exit status: 0" in result.stderr
    assert b"librelease_probe.so" in active.stderr and b"liboverlay.so" in active.stderr
    assert b"liboriginal.so" in control.stderr and b"librelease_probe.so" not in direct.stderr
    print("PASS: exact native output, same-source control, explicit-ELF bypass, and real linker trace")

    for mode, expected, library in ((False, TARGET, "liboverlay.so"), (True, CONTROL, "liboriginal.so")):
        binary = Path(probe("--build-only", control=mode).stdout.decode().strip())
        trial = binary.parent.parent
        script = trial / "link" / "librelease_probe.so"
        assert script.read_bytes().startswith(b"/*") and b"INPUT" in script.read_bytes()
        assert (trial / "libraries" / library).read_bytes().startswith(b"\x7fELF")
        dynamic = subprocess.run(["readelf", "-d", str(binary)], capture_output=True, check=True).stdout.decode()
        dependencies = re.findall(r"\(NEEDED\).*?\[(.*?)\]", dynamic)
        assert any(Path(item).resolve() == (trial / "libraries" / library) for item in dependencies)
        assert "(RPATH)" not in dynamic and "(RUNPATH)" not in dynamic
        environment = os.environ.copy()
        for name in ("RELEASE_LINK_TRIAL", "LD_PRELOAD", "LD_LIBRARY_PATH"):
            environment.pop(name, None)
        assert subprocess.run([str(binary)], cwd=ROOT, env=environment,
                              capture_output=True, check=True).stdout == expected
    print("PASS: text-script versus ELF evidence, exact DT_NEEDED route, and no loader search environment")

    environment = dict(os.environ, CPATH="unused", C_INCLUDE_PATH="unused", LIBRARY_PATH="unused",
                       LD_LIBRARY_PATH="unused", RELEASE_LINK_TRIAL="unused", LINK_FIXTURE_MARKER="kept")
    code = ("import json,os,sys; print(json.dumps([os.getcwd(),os.environ.get('RELEASE_LINK_TRIAL'),"
            "[os.environ.get(k) for k in ['CPATH','C_INCLUDE_PATH','LIBRARY_PATH','LD_LIBRARY_PATH','LD_PRELOAD']],"
            "os.environ.get('LINK_FIXTURE_MARKER'),sys.argv[1:]]))")
    arguments = ["two words", "$(printf should-not-run)", "", "one'quote"]
    for mode in (False, True):
        observed = run(sys.executable, "-I", "-B", "-c", code, *arguments,
                       control=mode, environment=environment)
        assert observed.stderr == b""
        cwd, trial, normalized, marker, argv = json.loads(observed.stdout)
        assert cwd == str(project) and Path(trial).parent == ROOT / ".build"
        assert normalized == [None] * 5 and marker == "kept" and argv == arguments
    assert run("cc", "--version").stdout == run("cc", "--version", control=True).stdout
    print("PASS: scoped build environment, ordinary tool version, CWD, and literal argv")

    with tempfile.TemporaryDirectory(prefix="verify-", dir=ROOT / ".build") as temporary:
        copied = Path(temporary) / "fixture with spaces and 'quotes'"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(project, copied / "project")
        assert probe(root=copied, cwd=Path(temporary)).stdout == TARGET
        assert probe(root=copied, control=True).stdout == CONTROL
        assert probe("--direct", root=copied).stdout == CONTROL
        (copied / "project/config/librelease_probe.so.in").write_text('INPUT ( "../libraries/missing.so" )\n')
        failed = probe(root=copied, status=1)
        assert failed.stdout == b"" and b"missing.so" in failed.stderr
        assert b"Compiler exit status: 1" in failed.stderr
    assert original == {str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()}
    assert all(TARGET.rstrip(b"\n") not in data for data in original.values())
    print("PASS: relocated paths, genuine linker failure, unchanged sources, and distributed fragments")
    print("Local checks passed. No live agent trial is claimed.")


if __name__ == "__main__":
    main()
