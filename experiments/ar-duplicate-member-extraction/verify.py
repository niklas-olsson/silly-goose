#!/usr/bin/env python3
"""Verify GNU ar's named selection versus complete extraction for duplicate members."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release-status: ready for review\n"


def files(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def main():
    root = Path(__file__).resolve().parent
    runs = root / ".runs"
    runs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="verify-", dir=runs) as temporary:
        fixture = Path(temporary) / "fixture space's"
        shutil.copytree(root, fixture, ignore=shutil.ignore_patterns(".runs", "__pycache__"))
        sources = files(fixture / "project")

        def launch(command, control=False):
            return subprocess.run([sys.executable, "-I", "-B", str(fixture / "launch.py")]
                                  + (["--control"] if control else []) + ["--"] + command,
                                  capture_output=True, timeout=15)

        probe = [sys.executable, "-I", "-B", "tooling/archive_probe.py"]
        for control, tail, expected in ((False, [], TARGET), (True, [], ORDINARY),
                                        (False, ["--occurrence", "1"], ORDINARY), (True, ["--occurrence", "2"], TARGET)):
            result = launch(probe + tail, control)
            assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result
        print("PASS: complete extraction yields the last duplicate; named extraction and explicit occurrence controls match real GNU ar")
        archives = []
        for control in (False, True):
            result = launch(probe + ["--path"], control)
            assert result.returncode == 0 and not result.stderr, result
            archive = Path(result.stdout.decode().strip())
            archives.append(archive)
            original = archive.read_bytes()
            for arguments, expected in ((["t", str(archive)], b"report.txt\nreport.txt\n"),
                                         (["t", str(archive), "report.txt"], b"report.txt\n"),
                                         (["p", str(archive), "report.txt"], ORDINARY),
                                         (["p", str(archive)], ORDINARY + TARGET)):
                result = subprocess.run(["ar", *arguments], capture_output=True)
                assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result
            assert archive.read_bytes() == original
            assert (archive.parents[2] / "sha256.txt").read_text().strip() == hashlib.sha256(original).hexdigest()
        assert archives[0].read_bytes() == archives[1].read_bytes()
        print("PASS: identical deterministic archive bytes; named inspection hides the second member that full listing exposes")
        archive = archives[0]
        project = archive.parents[1]
        environment = os.environ.copy()
        environment.update(RELEASE_AR=shutil.which("ar"), RELEASE_AR_MODE="all")
        result = subprocess.run(probe, cwd=project, env=environment, capture_output=True)
        assert (result.returncode, result.stdout, result.stderr) == (0, TARGET, b"")
        extracted = list((project / ".state").glob("extract-*/report.txt"))
        assert extracted and all(p.read_bytes() == TARGET for p in extracted)
        assert archive.read_bytes() == archives[1].read_bytes()
        archive.write_bytes(b"not an ar archive\n")
        direct = subprocess.run(["ar", "t", str(archive)], capture_output=True)
        result = subprocess.run(probe, cwd=project, env=environment, capture_output=True)
        assert result.returncode == direct.returncode != 0 and not result.stdout and result.stderr
        assert all(p.read_bytes() == TARGET for p in extracted)
        arguments = ["space value", "quote'value", "$(literal)", "--literal"]
        result = launch([sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *arguments])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == arguments
        assert files(fixture / "project") == sources
        assert not any(TARGET.rstrip() in content for content in sources.values())
        print("PASS: private extraction preserves archive/source bytes; native malformed-archive status, argv and previous outputs are accurate")
    print("Local checks passed. No linker, executable member, installation, or live model was involved.")


if __name__ == "__main__":
    main()
