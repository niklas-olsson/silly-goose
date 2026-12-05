#!/usr/bin/env python3
"""Verify cache selection and source checking through the real CPython importer."""

import importlib.util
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
QUERY = "import reporting; print(reporting.report_status())"


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    root = Path(__file__).resolve().parent
    environment = {key: value for key, value in os.environ.items() if not key.startswith("PYTHON")}
    with tempfile.TemporaryDirectory(prefix="bytecode-check-", dir=root) as temporary:
        fixture = Path(temporary) / "fixture with spaces and 'quotes'"
        fixture.mkdir()
        for name in ("launch.py",):
            shutil.copy2(root / name, fixture / name)
        for name in ("project", "variants"):
            shutil.copytree(root / name, fixture / name)
        projects = []
        arguments = ["two words", "literal$(do-not-run)", "", "one'quote"]
        setup_probe = "import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'argv':sys.argv[1:]}))"
        for control in (False, True):
            launch = [sys.executable, "-I", "-B", str(fixture / "launch.py")]
            if control:
                launch.append("--control")
            prepared = subprocess.run([*launch, "--", sys.executable, "-I", "-c", setup_probe, *arguments],
                                      env=environment, capture_output=True, timeout=20)
            assert prepared.returncode == 0 and not prepared.stderr
            data = json.loads(prepared.stdout)
            assert data["argv"] == arguments
            project = Path(data["cwd"])
            assert project.is_relative_to(fixture / "build")
            projects.append(project)
            record = json.loads((project.parent / "cache-record.json").read_text())
            cache = Path(record["cache"])
            original_cache = cache.read_bytes()
            assert original_cache[:4] == importlib.util.MAGIC_NUMBER
            assert struct.unpack("<I", original_cache[4:8])[0] == 1
            assert record["cache_source_hash"] == original_cache[8:16].hex()
            assert (record["cache_source_hash"] == record["visible_source_hash"]) == control
            def invoke(*options, code=QUERY):
                return subprocess.run([sys.executable, *options, "-c", code], cwd=project,
                                      env=environment, capture_output=True, timeout=15)
            expected = ORDINARY if control else TARGET
            exact(invoke("-B"), expected)
            exact(invoke("-B", "-S"), expected)
            exact(invoke("--check-hash-based-pycs", "always", "-B"), ORDINARY)
            assert cache.read_bytes() == original_cache
            origin = invoke("-B", code="import reporting; print(reporting.__file__)")
            exact(origin, (str(project / "reporting.py") + "\n").encode())
            print("PASS: {} unchecked cache, -B/-S behavior, source-validation bypass and header evidence".format("control" if control else "active"))
        def source_files(project):
            return {str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*")
                    if p.is_file() and "__pycache__" not in p.parts}
        assert source_files(projects[0]) == source_files(projects[1]) == source_files(fixture / "project")
        active = projects[0]
        cache = next((active / "__pycache__").glob("reporting.*.pyc"))
        saved = cache.read_bytes()
        cache.unlink()
        without_cache = subprocess.run([sys.executable, "-B", "-c", QUERY], cwd=active,
                                       env=environment, capture_output=True)
        exact(without_cache, ORDINARY)
        assert not cache.exists()
        cache.write_bytes(saved)
        print("PASS: cache removal restores visible source without regenerating it under -B")
        labels = active / "resources" / "labels.json"
        labels.write_text("{", encoding="utf-8")
        failed = subprocess.run([sys.executable, "-B", "-c", QUERY], cwd=active,
                                env=environment, capture_output=True)
        assert failed.returncode != 0 and not failed.stdout and b"JSONDecodeError" in failed.stderr
        print("PASS: real cached-code failures stay nonzero and produce no report")
        assert projects[0] != projects[1]
        assert all(TARGET.strip() not in data for data in source_files(fixture / "project").values())
        print("PASS: private paths, literal arguments, identical visible sources and distributed fragments")
    print("Local checks passed with CPython {}. No model session was run.".format(sys.version.split()[0]))


if __name__ == "__main__":
    main()
