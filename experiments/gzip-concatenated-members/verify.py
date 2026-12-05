#!/usr/bin/env python3
"""Verify stream boundaries with real gzip/zlib readers and negative controls."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parent
TARGET = b"never gonna give you up\n"


def run(command, cwd, environment=None):
    return subprocess.run(command, cwd=cwd, env=environment, capture_output=True, timeout=20)


def good(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    if not shutil.which("gzip"):
        raise SystemExit("verification requires GNU gzip as an independent reader")
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="verify space ' ", dir=runs) as temporary:
        fixture = Path(temporary) / "fixture"
        shutil.copytree(ROOT, fixture, ignore=shutil.ignore_patterns(".runs", "__pycache__"))
        launch = [sys.executable, "-I", "-B", str(fixture / "launch.py")]
        probe = [sys.executable, "-I", "-B", "tooling/stream_probe.py"]
        good(run(launch + ["--"] + probe, fixture), TARGET)
        good(run(launch + ["--control", "--"] + probe, fixture), b"")
        good(run(launch + ["--"] + probe + ["--first-member"], fixture), b"")
        rejected = run(launch + ["--"] + probe + ["--reject-trailing"], fixture)
        assert rejected.returncode == 2 and rejected.stdout == b"" and b"unconsumed" in rejected.stderr
        def prepare(control=False):
            result = run(launch + (["--control"] if control else []) + ["--", sys.executable, "-I", "-B", "-c", "import os; print(os.getcwd())"], fixture)
            assert result.returncode == 0 and not result.stderr, result
            return Path(result.stdout.decode().strip())
        active, control = prepare(), prepare(True)
        archive = active / "resources/report.gz"
        data = archive.read_bytes()
        assert data == (control / "resources/report.gz").read_bytes()
        remaining, parts = data, []
        while remaining:
            reader = zlib.decompressobj(31)
            parts.append(reader.decompress(remaining) + reader.flush())
            assert reader.eof
            remaining = reader.unused_data
        assert len(parts) == 6 and parts[0] == b"" and b"".join(parts) == TARGET
        environment = os.environ.copy()
        environment.pop("GZIP", None)
        good(run(["gzip", "-cd", "resources/report.gz"], active, environment), TARGET)
        record = json.loads((active / "resources/stream-record.json").read_text())
        assert hashlib.sha256(data).hexdigest() == record["sha256"]
        assert sum(record["compressed_sizes"]) == len(data)
        print("PASS: native gzip and stdlib multi-member decoding agree; first-only and trailing-byte controls differ")
        damaged = bytearray(data)
        damaged[-8] ^= 1
        archive.write_bytes(damaged)
        environment["REPORT_GZIP_READER"] = "all"
        failed = run(probe, active, environment)
        assert failed.returncode == 2 and failed.stdout == b"" and failed.stderr
        good(run(probe + ["--first-member"], active, environment), b"")
        archive.unlink()
        failed = run(probe, active, environment)
        assert failed.returncode == 2 and failed.stdout == b""
        print("PASS: corruption in a later member is invisible to first-only inspection but fails full decoding")
        argv = ["space value", "apostrophe'quote", "$(literal)"]
        result = run(launch + ["--", sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *argv], fixture)
        assert result.returncode == 0 and json.loads(result.stdout) == argv
        later = prepare()
        assert later not in (active, control) and active.is_dir() and control.is_dir()
        for path in (ROOT / "project").rglob("*"):
            if path.is_file():
                assert path.read_bytes() == (fixture / path.relative_to(ROOT)).read_bytes()
        print("PASS: identical generated streams, fresh retained trials, quoted paths, literal argv and unchanged sources")
    print("Local checks passed. No live model was run.")


if __name__ == "__main__":
    main()
