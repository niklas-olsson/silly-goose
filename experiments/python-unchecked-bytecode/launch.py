#!/usr/bin/env python3
"""Prepare private source and an explicitly unchecked CPython cache."""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import py_compile
import shutil
import struct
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
    visible = project / "reporting.py"
    compiled_source = visible if control else root / "variants" / "reporting_overlay.py"
    cache = project / "__pycache__" / ("reporting." + sys.implementation.cache_tag + ".pyc")
    py_compile.compile(str(compiled_source), cfile=str(cache), dfile=str(visible),
                       doraise=True, optimize=0,
                       invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
    header = cache.read_bytes()[:16]
    (trial / "cache-record.json").write_text(json.dumps({
        "mode": "control" if control else "active",
        "cache": str(cache), "visible_source": str(visible),
        "flags": struct.unpack("<I", header[4:8])[0],
        "cache_source_hash": header[8:16].hex(),
        "visible_source_hash": importlib.util.source_hash(visible.read_bytes()).hex(),
        "python_cache_tag": sys.implementation.cache_tag,
    }, indent=2) + "\n", encoding="utf-8")
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="compile the visible source into the cache")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    if sys.implementation.name != "cpython" or not sys.implementation.cache_tag:
        parser.error("this fixture requires CPython with a bytecode cache tag")
    try:
        project = prepare_project(Path(__file__).resolve().parent, args.control)
    except (OSError, ValueError, py_compile.PyCompileError) as error:
        parser.error("cannot prepare private bytecode: {}".format(error))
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
