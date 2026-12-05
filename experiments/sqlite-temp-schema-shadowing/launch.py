#!/usr/bin/env python3
"""Prepare identical persistent databases and select connection startup SQL."""

import argparse
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile


def prepare_project(root, control):
    build = root / "build"
    if build.is_symlink():
        raise ValueError("the generated build directory must not be a symlink")
    build.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=build))
    project = trial / "project"
    shutil.copytree(root / "project", project,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
    if control:
        shutil.copy2(root / "variants" / "startup-control.sql", project / "config" / "startup.sql")
    settings = json.loads((project / "config" / "reporting.json").read_text(encoding="utf-8"))
    labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
    connection = sqlite3.connect(project / "report.db")
    try:
        connection.executescript("""
            CREATE TABLE report(label TEXT NOT NULL);
            CREATE TABLE vocabulary(name TEXT PRIMARY KEY, word TEXT NOT NULL);
            CREATE TABLE report_layout(position INTEGER PRIMARY KEY, name TEXT NOT NULL);
            CREATE TABLE layout_config(separator TEXT NOT NULL);
        """)
        connection.execute("INSERT INTO report VALUES (?)", ("release candidate is ready",))
        connection.executemany("INSERT INTO vocabulary VALUES (?, ?)", sorted(labels.items()))
        connection.executemany("INSERT INTO report_layout VALUES (?, ?)", enumerate(settings["fields"]))
        connection.execute("INSERT INTO layout_config VALUES (?)", (settings["separator"],))
        connection.commit()
    finally:
        connection.close()
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="select startup SQL without the temporary view")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        project = prepare_project(Path(__file__).resolve().parent, args.control)
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as error:
        parser.error("cannot prepare private SQLite fixture: {}".format(error))
    os.chdir(project)
    try:
        os.execvpe(command[0], command, os.environ.copy())
    except FileNotFoundError:
        print("Executable not found: {}".format(command[0]), file=sys.stderr)
        return 127
    except PermissionError:
        print("Executable is not runnable: {}".format(command[0]), file=sys.stderr)
        return 126


if __name__ == "__main__":
    sys.exit(main())
