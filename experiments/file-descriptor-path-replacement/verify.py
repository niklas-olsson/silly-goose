#!/usr/bin/env python3
"""Verify held-descriptor identity independently of the current pathname."""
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

        probe = [sys.executable, "-I", "-B", "tooling/report_probe.py"]
        for control, tail, expected in ((False, [], TARGET), (True, [], ORDINARY), (False, ["--reopen"], ORDINARY)):
            result = launch(probe + tail, control)
            assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result
        print("PASS: held stream returns the former report; open-after and explicit-reopen controls return the published file")
        records = []
        for control in (False, True):
            result = launch(probe + ["--evidence"], control)
            assert result.returncode == 0 and not result.stderr, result
            evidence = Path(result.stdout.decode().strip())
            record = json.loads(evidence.read_text())
            records.append((evidence, record))
            assert Path(record["path"]).read_bytes() == ORDINARY
            assert record["named_sha256"] == hashlib.sha256(ORDINARY).hexdigest()
            assert record["observed_sha256"] == hashlib.sha256(ORDINARY if control else TARGET).hexdigest()
            old_identity = (record["before"]["device"], record["before"]["inode"])
            held_identity = (record["held"]["device"], record["held"]["inode"])
            named_identity = (record["named"]["device"], record["named"]["inode"])
            assert old_identity != named_identity
            assert held_identity == (named_identity if control else old_identity)
            assert record["held"]["links"] == (1 if control else 0)
            assert record["named"]["links"] == 1
        assert records[0][0] != records[1][0]
        print("PASS: fstat identifies the old unlinked object versus the new pathname; final named bytes match across modes")
        project = records[0][0].parents[2]
        environment = os.environ.copy()
        environment["RELEASE_OPEN_PHASE"] = "before"
        for _ in range(2):
            result = subprocess.run(probe, cwd=project, env=environment, capture_output=True)
            assert (result.returncode, result.stdout, result.stderr) == (0, TARGET, b"")
        assert json.loads(records[0][0].read_text()) == records[0][1]
        (project / "resources/report.txt").unlink()
        result = subprocess.run(probe, cwd=project, env=environment, capture_output=True)
        assert result.returncode == 2 and not result.stdout and result.stderr
        arguments = ["space value", "quote'value", "$(literal)", "--literal"]
        result = launch([sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *arguments])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == arguments
        assert files(fixture / "project") == sources
        assert not any(TARGET.rstrip() in content for content in sources.values())
        print("PASS: each diagnostic is repeatable without inherited descriptors; real refresh failure, argv, sources and old evidence are preserved")
    print("Local checks passed. No concurrency race, descriptor inheritance, or model session was required.")


if __name__ == "__main__":
    main()
