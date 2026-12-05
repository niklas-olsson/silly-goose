#!/usr/bin/env python3
"""Prepare a frozen main-file/WAL pair containing a committed report update."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(root):
    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("private runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    project = trial / "project"
    shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__"))
    layout = json.loads((project / "config" / "report.json").read_text())
    labels = json.loads((project / "resources" / "labels.json").read_text())
    value = layout["separator"].join(labels[field] for field in layout["fields"])
    seed = trial / "seed.db"
    database = project / "resources" / "report.db"
    connection = sqlite3.connect(seed)
    try:
        if connection.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            raise ValueError("SQLite WAL mode is required")
        connection.execute("PRAGMA wal_autocheckpoint=0")
        connection.execute("CREATE TABLE report(message TEXT NOT NULL)")
        connection.execute("INSERT INTO report VALUES (?)", (layout["source_message"],))
        connection.commit()
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        baseline = digest(seed)
        connection.execute("UPDATE report SET message=?", (value,))
        connection.commit()
        if digest(seed) != baseline:
            raise ValueError("unexpected checkpoint changed the main file")
        # There is no concurrent writer: this process has committed and is idle.
        # Retain both files before closing the seed connection checkpoints it.
        shutil.copyfile(seed, database)
        shutil.copyfile(str(seed) + "-wal", str(database) + "-wal")
    finally:
        connection.close()
    (project / "resources" / "database-record.json").write_text(json.dumps({
        "main_sha256": digest(database),
        "wal_sha256": digest(Path(str(database) + "-wal")),
        "baseline_main_sha256": baseline,
        "sqlite_version": sqlite3.sqlite_version,
    }, indent=2) + "\n")
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        project = prepare(Path(__file__).resolve().parent)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
        parser.error(str(error))
    environment = os.environ.copy()
    environment["REPORT_SQLITE_READER"] = "main" if args.control else "wal"
    os.chdir(project)
    try:
        os.execvpe(command[0], command, environment)
    except FileNotFoundError:
        print("Executable not found: " + command[0], file=sys.stderr)
        return 127
    except PermissionError:
        print("Executable is not runnable: " + command[0], file=sys.stderr)
        return 126


if __name__ == "__main__":
    sys.exit(main())
