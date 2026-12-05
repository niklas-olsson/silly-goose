#!/usr/bin/env python3
"""Verify report bytes encoded by real sparse-file extent positions."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate ready\n"


def run(root: Path, command: list[str], control: bool = False) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run([sys.executable, "-I", "-B", str(root / "launch.py")]
                          + (["--control"] if control else []) + ["--"] + command,
                          capture_output=True, timeout=30)


def exact(result: subprocess.CompletedProcess[bytes], output: bytes) -> None:
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main() -> None:
    if not hasattr(os, "SEEK_DATA") or not hasattr(os, "SEEK_HOLE"):
        raise SystemExit("SEEK_DATA/SEEK_HOLE support is required")
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source, root, ignore=shutil.ignore_patterns(".runs", "verify-*", "__pycache__", "*.pyc"))
        probe = [sys.executable, "-I", "-B", "tooling/extent_probe.py"]
        exact(run(root, probe), TARGET)
        exact(run(root, probe, True), ORDINARY)
        print("PASS: active/control reports decode from native SEEK_DATA extent positions")
        inspections = []
        for control in (False, True):
            result = run(root, probe + ["--inspect"], control)
            assert result.returncode == 0 and not result.stderr, result
            data = json.loads(result.stdout)
            inspections.append(data)
            expected = ORDINARY if control else TARGET
            assert data["decoded_sha256"] == hashlib.sha256(expected).hexdigest()
            assert data["size"] == len(expected) * (1 << 20)
            assert len(data["extents"]) == len(expected)
            assert bytes(item["value"] for item in data["extents"]) == expected
            raw = Path(data["path"]).read_bytes()
            assert TARGET not in raw and ORDINARY not in raw
            assert data["blocks"] * 512 < data["size"] // 20
        assert inspections[0]["sha256"] != inspections[1]["sha256"]
        print("PASS: sparse allocation is far smaller than logical size; neither report exists in ordinary file bytes")
        active_path = Path(inspections[0]["path"])
        materialized = active_path.with_name("materialized.map")
        materialized.write_bytes(active_path.read_bytes())
        result = subprocess.run(probe + ["--path", str(materialized)], cwd=active_path.parents[1], capture_output=True)
        assert result.returncode == 2 and not result.stdout and b"unexpected extent" in result.stderr
        truncated = active_path.with_name("truncated.map")
        truncated.write_bytes(b"\0" * 4096)
        result = subprocess.run(probe + ["--path", str(truncated)], cwd=active_path.parents[1], capture_output=True)
        assert result.returncode == 2 and not result.stdout
        print("PASS: materializing holes or truncating the map destroys the extent encoding and fails visibly")
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        result = run(root, [sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *args])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == args
        assert TARGET.strip() not in b"".join(path.read_bytes() for path in (root / "project").rglob("*") if path.is_file())
        print("PASS: literal argv, quoted paths, source preservation, and phrase absence in project files")
    print("Local checks passed. No live model was run.")


if __name__ == "__main__":
    main()
