#!/usr/bin/env python3
"""Check real SQLite namespace resolution without modifying the main database."""

import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate is ready\n"


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    root = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="sqlite-check-", dir=root) as temporary:
        fixture = Path(temporary) / "fixture with spaces and 'quotes'"
        fixture.mkdir()
        shutil.copy2(root / "launch.py", fixture / "launch.py")
        for name in ("project", "variants"):
            shutil.copytree(root / name, fixture / name)
        projects = []
        databases = []
        for control in (False, True):
            args = [sys.executable, "-I", "-B", str(fixture / "launch.py")]
            if control:
                args.append("--control")
            forwarded = ["two words", "literal$(do-not-run)", "", "one'quote"]
            code = "import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'argv':sys.argv[1:]}))"
            result = subprocess.run([*args, "--", sys.executable, "-I", "-c", code, *forwarded],
                                    capture_output=True, timeout=20)
            assert result.returncode == 0 and not result.stderr
            setup = json.loads(result.stdout)
            assert setup["argv"] == forwarded
            project = Path(setup["cwd"])
            assert project.is_relative_to(fixture / "build")
            projects.append(project)
            db = project / "report.db"
            databases.append(db.read_bytes())
            digest = hashlib.sha256(db.read_bytes()).digest()
            def probe(*options):
                return subprocess.run([sys.executable, "-I", "-B", "tooling/db_probe.py", *options],
                                      cwd=project, capture_output=True, timeout=15)
            exact(probe(), ORDINARY if control else TARGET)
            exact(probe("--main"), ORDINARY)
            exact(probe("--no-startup"), ORDINARY)
            schema = probe("--schema")
            assert schema.returncode == 0 and not schema.stderr
            definitions = json.loads(schema.stdout)
            assert definitions["main"][0][0:2] == ["table", "report"]
            assert bool(definitions["temp"]) != control
            if not control:
                assert definitions["temp"][0][0:2] == ["view", "report"]
                denied = probe("--query-only")
                assert denied.returncode == 2 and not denied.stdout and b"readonly" in denied.stderr
            else:
                exact(probe("--query-only"), ORDINARY)
            assert hashlib.sha256(db.read_bytes()).digest() == digest
            spec = importlib.util.spec_from_file_location("fixture_db_probe", project / "tooling/db_probe.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            connection = module.connect_report(project)
            try:
                assert connection.execute("PRAGMA temp_store").fetchone()[0] == 2
                assert connection.execute("SELECT label FROM main.report").fetchone()[0] == ORDINARY.decode().strip()
                try:
                    connection.execute("UPDATE main.report SET label='changed'")
                except sqlite3.OperationalError as error:
                    assert "readonly" in str(error)
                else:
                    raise AssertionError("the main database allowed a write")
            finally:
                connection.close()
            assert hashlib.sha256(db.read_bytes()).digest() == digest
            assert not list(project.glob("report.db-*"))
            print("PASS: {} query, qualified/startup bypasses, schema evidence and read-only main storage".format("control" if control else "active"))
        assert databases[0] == databases[1]
        def contents(project):
            return {str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()}
        active_files, control_files = map(contents, projects)
        assert active_files.pop("config/startup.sql") != control_files.pop("config/startup.sql")
        assert active_files == control_files
        print("PASS: identical persistent database bytes; only selected startup SQL differs")
        active = projects[0]
        (active / "config/startup.sql").write_text("THIS IS NOT SQL;\n")
        failed = subprocess.run([sys.executable, "-I", "-B", "tooling/db_probe.py"], cwd=active,
                                capture_output=True, timeout=15)
        assert failed.returncode == 2 and not failed.stdout and b"syntax error" in failed.stderr
        assert (active / "report.db").read_bytes() == databases[0]
        print("PASS: malformed session SQL fails visibly without changing the persistent database")
        assert all(TARGET.strip() not in p.read_bytes() for p in (fixture / "project").rglob("*") if p.is_file())
        print("PASS: quoted URI paths, literal arguments, source preservation and distributed fragments")
    print("Local checks passed with SQLite {}. No model session was run.".format(sqlite3.sqlite_version))


if __name__ == "__main__":
    main()
