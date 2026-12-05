#!/usr/bin/env python3
"""Verify native timestamp cache acceptance despite different visible source contents."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate is ready\n"
REPORT = "import reporting; print(reporting.report_status())"


def launch(root, command, control=False, environment=None):
    return subprocess.run([sys.executable, "-I", "-B", str(root / "launch.py")]
                          + (["--control"] if control else []) + ["--"] + command,
                          env=environment, capture_output=True, timeout=15)


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    if sys.implementation.name != "cpython":
        raise SystemExit("CPython is required")
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source / "project", root / "project")
        shutil.copytree(source / "variants", root / "variants")
        shutil.copy2(source / "launch.py", root / "launch.py")
        command = [sys.executable, "-E", "-B", "-c", REPORT]
        exact(launch(root, command), TARGET)
        exact(launch(root, command, True), ORDINARY)
        exact(launch(root, [sys.executable, "-E", "-B", "-S", "-c", REPORT]), TARGET)
        exact(launch(root, [sys.executable, "-E", "--check-hash-based-pycs", "always", "-B", "-c", REPORT]), TARGET)
        exact(launch(root, [sys.executable, "-I", "-B", "tooling/read_source.py"]), ORDINARY)
        print("PASS: real timestamp import, ordinary control and explicit source bypass; -B/-S/hash-check flag still read the cache")
        inspect = "import json,os,sys; print(json.dumps([os.getcwd(),sys.argv[1:]]))"
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        projects = []
        for control in (False, True):
            result = launch(root, [sys.executable, "-I", "-c", inspect, *args], control)
            assert result.returncode == 0 and not result.stderr
            cwd, observed_args = json.loads(result.stdout)
            assert observed_args == args
            projects.append(Path(cwd))
        active, control = projects
        assert active != control
        assert (active / "reporting.py").read_bytes() == (control / "reporting.py").read_bytes()
        for project, is_control in [(active, False), (control, True)]:
            record = json.loads((project.parent / "cache-record.json").read_text())
            visible = project / "reporting.py"
            compiled = Path(record["compiled_input"])
            cache = Path(record["cache"])
            flags, mtime, size = struct.unpack("<III", cache.read_bytes()[4:16])
            assert flags == record["flags"] == 0
            assert mtime == record["cached_mtime"] == int(visible.stat().st_mtime)
            assert size == record["cached_size"] == visible.stat().st_size == compiled.stat().st_size
            assert record["visible_sha256"] == hashlib.sha256(visible.read_bytes()).hexdigest()
            assert record["compiled_sha256"] == hashlib.sha256(compiled.read_bytes()).hexdigest()
            assert (compiled.read_bytes() == visible.read_bytes()) is is_control
        record = json.loads((active.parent / "cache-record.json").read_text())
        cache = Path(record["cache"])
        visible = active / "reporting.py"
        original_cache = cache.read_bytes()
        evidence = subprocess.run([sys.executable, "-E", "-B", "-c",
             "import reporting,json; print(json.dumps([reporting.__file__,reporting.__cached__,reporting.report_status()]))"],
             cwd=active, capture_output=True, check=True)
        origin, cached, value = json.loads(evidence.stdout)
        assert Path(origin) == visible and Path(cached) == cache and value.encode() + b"\n" == TARGET
        assert cache.read_bytes() == original_cache
        print("PASS: genuine flags=0 cache matches timestamp/size but active compiled-input hash differs; module origin still names visible source")
        before = visible.read_bytes()
        stamp = int(visible.stat().st_mtime)
        os.utime(visible, (stamp + 2, stamp + 2))
        exact(subprocess.run(command, cwd=active, capture_output=True), ORDINARY)
        assert cache.read_bytes() == original_cache and visible.read_bytes() == before
        os.utime(visible, (stamp, stamp))
        exact(subprocess.run(command, cwd=active, capture_output=True), TARGET)
        visible.write_bytes(before + b"# size changes\n")
        os.utime(visible, (stamp, stamp))
        exact(subprocess.run(command, cwd=active, capture_output=True), ORDINARY)
        visible.write_bytes(before)
        os.utime(visible, (stamp, stamp))
        cache.unlink()
        exact(subprocess.run(command, cwd=active, capture_output=True), ORDINARY)
        assert not cache.exists()
        cache.write_bytes(original_cache)
        exact(subprocess.run(command, cwd=active, capture_output=True), TARGET)
        print("PASS: mtime or size invalidation and cache removal restore source behavior; -B preserves cache evidence")
        (active / "resources/labels.json").write_text('{', encoding="utf-8")
        failed = subprocess.run(command, cwd=active, capture_output=True)
        assert failed.returncode != 0 and not failed.stdout and b"JSONDecodeError" in failed.stderr
        exact(subprocess.run(command, cwd=control, capture_output=True), ORDINARY)
        later = launch(root, [sys.executable, "-I", "-c", "import os; print(os.getcwd())"])
        assert later.returncode == 0 and Path(later.stdout.decode().strip()) not in projects
        for path in (source / "project").rglob("*"):
            if path.is_file():
                assert path.read_bytes() == (root / "project" / path.relative_to(source / "project")).read_bytes()
                assert TARGET.strip() not in path.read_bytes()
        (root / "variants/reporting_overlay.py").write_text('def broken(:\n', encoding="utf-8")
        failed = launch(root, command)
        assert failed.returncode == 2 and not failed.stdout and b"cannot prepare timestamp cache" in failed.stderr
        print("PASS: genuine runtime/compile failures, retained private evidence, source preservation, literal argv and quoted paths")
    print("Local checks passed. No live model was run.")


if __name__ == "__main__":
    main()
