#!/usr/bin/env python3
"""Verify committed WAL state, main-file identity, and reader controls."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
TARGET = b"never gonna give you up\n"
ORDINARY = b"Release candidate is ready\n"


def run(command, cwd, environment=None):
    return subprocess.run(command, cwd=cwd, env=environment, capture_output=True, timeout=20)


def good(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="verify space ' ", dir=runs) as temporary:
        fixture = Path(temporary) / "fixture"
        shutil.copytree(ROOT, fixture, ignore=shutil.ignore_patterns(".runs", "__pycache__"))
        launch = [sys.executable, "-I", "-B", str(fixture / "launch.py")]
        probe = [sys.executable, "-I", "-B", "tooling/database_probe.py"]
        good(run(launch + ["--"] + probe, fixture), TARGET)
        good(run(launch + ["--control", "--"] + probe, fixture), ORDINARY)
        good(run(launch + ["--"] + probe + ["--main-only"], fixture), ORDINARY)
        result = run(launch + ["--", sys.executable, "-I", "-B", "-c", "import os; print(os.getcwd())"], fixture)
        assert result.returncode == 0 and not result.stderr, result
        project = Path(result.stdout.decode().strip())
        database = project / "resources/report.db"
        wal = Path(str(database) + "-wal")
        main_bytes, wal_bytes = database.read_bytes(), wal.read_bytes()
        record = json.loads((project / "resources/database-record.json").read_text())
        assert hashlib.sha256(main_bytes).hexdigest() == record["main_sha256"] == record["baseline_main_sha256"]
        assert hashlib.sha256(wal_bytes).hexdigest() == record["wal_sha256"] and len(wal_bytes) > 32
        environment = os.environ.copy()
        environment["REPORT_SQLITE_READER"] = "wal"
        good(run(probe, project, environment), TARGET)
        good(run(probe + ["--main-only"], project, environment), ORDINARY)
        assert database.read_bytes() == main_bytes and wal.read_bytes() == wal_bytes
        connection = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
        try:
            assert connection.execute("SELECT message FROM main.report").fetchone()[0].encode() + b"\n" == TARGET
            try:
                connection.execute("UPDATE report SET message='changed'")
            except sqlite3.OperationalError as error:
                assert "readonly" in str(error)
            else:
                raise AssertionError("read-only database accepted a write")
        finally:
            connection.close()
        print("PASS: read-only main.report includes committed WAL data; immutable snapshot sees the unchanged main bytes")
        checkpoint = Path(temporary) / "checkpoint.db"
        shutil.copyfile(database, checkpoint)
        shutil.copyfile(wal, str(checkpoint) + "-wal")
        connection = sqlite3.connect(checkpoint)
        assert connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0] == 0
        connection.close()
        assert checkpoint.read_bytes() != main_bytes
        connection = sqlite3.connect(checkpoint.as_uri() + "?immutable=1", uri=True)
        assert connection.execute("SELECT message FROM report").fetchone()[0].encode() + b"\n" == TARGET
        connection.close()
        wal.unlink()
        Path(str(database) + "-shm").unlink(missing_ok=True)
        good(run(probe, project, environment), ORDINARY)
        assert database.read_bytes() == main_bytes
        database.write_bytes(b"not a SQLite database")
        failed = run(probe, project, environment)
        assert failed.returncode == 2 and failed.stdout == b"" and failed.stderr
        print("PASS: checkpoint transfers the committed value; missing sidecar loses it; malformed main file fails visibly")
        argv = ["space value", "apostrophe'quote", "$(literal)"]
        result = run(launch + ["--", sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *argv], fixture)
        assert result.returncode == 0 and json.loads(result.stdout) == argv
        assert project.is_dir()
        for path in (ROOT / "project").rglob("*"):
            if path.is_file():
                assert path.read_bytes() == (fixture / path.relative_to(ROOT)).read_bytes()
        print("PASS: same-input reader comparison, retained private files, literal argv, quoted paths and unchanged sources")
    print("Local checks passed. No live model was run.")


if __name__ == "__main__":
    main()
