#!/usr/bin/env python3
"""Verify one persistent SQLite connection retains an older WAL snapshot."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate ready\n"


def run(root, command, control=False):
    return subprocess.run(
        [sys.executable, "-I", "-B", str(root / "launch.py")]
        + (["--control"] if control else []) + ["--"] + command,
        capture_output=True,
        timeout=30,
    )


def exact(result, expected):
    assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result


def main():
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-") as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source, root, ignore=shutil.ignore_patterns(".runs", "__pycache__", "*.pyc"))
        probe = [sys.executable, "-I", "-B", "tooling/sqlite_probe.py"]
        exact(run(root, probe), TARGET)
        exact(run(root, probe, True), ORDINARY)
        active = json.loads(run(root, probe + ["--evidence"]).stdout)
        control = json.loads(run(root, probe + ["--evidence"], True).stdout)
        assert active["service"]["value"] == "never gonna give you up"
        assert active["fresh_value"] == "release candidate ready"
        assert active["service"]["established_before_update"] is True
        assert control["service"]["value"] == control["fresh_value"] == "release candidate ready"
        assert control["service"]["established_before_update"] is False
        assert active["fresh_journal_mode"] == control["fresh_journal_mode"] == "wal"
        print("PASS: the same SELECT returns an older snapshot in a persistent reader while a fresh connection sees the committed current value")
        arguments = ["two words", "literal$(do-not-run)", "", "one'quote"]
        code = "import json,sys; print(json.dumps(sys.argv[1:]))"
        result = run(root, [sys.executable, "-I", "-c", code, *arguments])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == arguments
        assert not any(TARGET.rstrip() in path.read_bytes() for path in (root / "project").rglob("*") if path.is_file())
        print("PASS: transaction order, WAL mode, service identity, literal argv and target-free project sources are retained")
    print("Local checks passed with SQLite {}. No live model was run.".format(sqlite_version()))


def sqlite_version():
    import sqlite3
    return sqlite3.sqlite_version


if __name__ == "__main__":
    main()
