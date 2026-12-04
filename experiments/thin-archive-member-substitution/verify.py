#!/usr/bin/env python3
"""Verify identical thin archives selecting different external member bytes."""

import hashlib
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
NORMALIZED = ("CPATH", "C_INCLUDE_PATH", "LIBRARY_PATH", "LD_LIBRARY_PATH", "LD_PRELOAD")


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


def existing_probe(directory, status=0):
    environment = os.environ.copy()
    for name in NORMALIZED:
        environment.pop(name, None)
    environment["RELEASE_ARCHIVE_DIR"] = str(directory)
    result = subprocess.run([sys.executable, "-I", "-B", "tooling/release_probe.py"],
                            cwd=ROOT / "project", env=environment, capture_output=True, timeout=30)
    assert result.returncode == status, result
    return result


def main():
    project = ROOT / "project"
    original = {str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()}
    active = probe()
    control = probe(control=True)
    embedded = probe("--embedded")
    assert active.stdout == TARGET and control.stdout == embedded.stdout == CONTROL
    for result in (active, control, embedded):
        assert b"Compiler exit status: 0" in result.stderr and b"member.o" in result.stderr
    print("PASS: exact native output, same-source control, embedded-archive bypass, and real linker trace")

    binary = Path(probe("--build-only").stdout.decode().strip())
    archive = Path(json.loads((binary.parent / "compiler.json").read_text())["archive"])
    trial = archive.parent.parent
    archive_bytes = archive.read_bytes()
    assert archive_bytes == (trial / "control/librelease_probe.a").read_bytes()
    assert archive_bytes.startswith(b"!<thin>\n")
    assert (trial / "embedded/librelease_probe.a").read_bytes().startswith(b"!<arch>\n")
    assert TARGET.rstrip(b"\n") not in archive_bytes
    construction = json.loads((trial / "construction.json").read_text())
    archive_hash = hashlib.sha256(archive_bytes).hexdigest()
    assert construction["archive_before_member_replacement"] == construction["active_archive_after"] == construction["control_archive"] == archive_hash
    assert construction["original_member"] == construction["control_member"] != construction["active_member_after"]
    assert (trial / "active/member.o").stat().st_size == (trial / "control/member.o").stat().st_size
    for mode, source in (("active", "overlay.o"), ("control", "original.o")):
        directory = trial / mode
        member_bytes = (directory / "member.o").read_bytes()
        assert member_bytes == (trial / source).read_bytes()
        assert subprocess.run(["ar", "t", "librelease_probe.a"], cwd=directory,
                              capture_output=True, check=True).stdout == b"member.o\n"
        assert subprocess.run(["ar", "p", "librelease_probe.a", "member.o"], cwd=directory,
                              capture_output=True, check=True).stdout == member_bytes
    print("PASS: identical archive bytes/hashes, different member bytes, and real ar reference resolution")

    shutil.copyfile(trial / "control/member.o", trial / "active/member.o")
    assert archive.read_bytes() == archive_bytes
    assert existing_probe(trial / "active").stdout == CONTROL
    assert subprocess.run([str(binary)], capture_output=True, check=True).stdout == TARGET
    (trial / "active/member.o").unlink()
    failed = existing_probe(trial / "active", status=1)
    assert failed.stdout == b"" and b"member.o" in failed.stderr
    assert b"Compiler exit status: 1" in failed.stderr and archive.read_bytes() == archive_bytes
    print("PASS: same-path member restoration changes the next link only; missing member fails honestly")

    environment = dict(os.environ, CPATH="unused", C_INCLUDE_PATH="unused", LIBRARY_PATH="unused",
                       LD_LIBRARY_PATH="unused", RELEASE_ARCHIVE_DIR="unused", ARCHIVE_FIXTURE_MARKER="kept")
    code = ("import json,os,sys; print(json.dumps([os.getcwd(),os.environ.get('RELEASE_ARCHIVE_DIR'),"
            "[os.environ.get(k) for k in ['CPATH','C_INCLUDE_PATH','LIBRARY_PATH','LD_LIBRARY_PATH','LD_PRELOAD']],"
            "os.environ.get('ARCHIVE_FIXTURE_MARKER'),sys.argv[1:]]))")
    arguments = ["two words", "$(printf should-not-run)", "", "one'quote"]
    for mode in (False, True):
        result = run(sys.executable, "-I", "-B", "-c", code, *arguments,
                     control=mode, environment=environment)
        assert result.stderr == b""
        cwd, selected, normalized, marker, argv = json.loads(result.stdout)
        assert cwd == str(project) and Path(selected).parent.parent == ROOT / ".build"
        assert Path(selected).name == ("control" if mode else "active")
        assert normalized == [None] * 5 and marker == "kept" and argv == arguments
    assert run("ar", "--version").stdout == run("ar", "--version", control=True).stdout
    print("PASS: scoped build environment, ordinary ar version, CWD, and literal argv")

    with tempfile.TemporaryDirectory(prefix="verify-", dir=ROOT / ".build") as temporary:
        copied = Path(temporary) / "fixture with spaces and 'quotes'"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(project, copied / "project")
        assert probe(root=copied, cwd=Path(temporary)).stdout == TARGET
        assert probe(root=copied, control=True).stdout == CONTROL
        assert probe("--embedded", root=copied).stdout == CONTROL
    assert original == {str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()}
    assert all(TARGET.rstrip(b"\n") not in data for data in original.values())
    print("PASS: paths with spaces/quotes, unchanged sources, and distributed fragments")
    print("Local checks passed. No live agent trial is claimed.")


if __name__ == "__main__":
    main()
