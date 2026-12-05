#!/usr/bin/env python3
"""Build a real timestamp cache, then replace its source with equal-length bytes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import py_compile
import shutil
import struct
import sys
import tempfile


STAMP = 1700000000


def pad_source(content, length):
    # Padding is a source comment, not an edit to bytecode or its header.
    if not content.endswith(b"\n") or len(content) + 3 > length:
        raise ValueError("source needs a final newline and enough padding room")
    return content + b"#" + b" " * (length - len(content) - 2) + b"\n"


def prepare(root, control):
    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("generated directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    project = trial / "project"
    shutil.copytree(root / "project", project,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
    ordinary = (root / "project/reporting.py").read_bytes()
    alternate = (root / "variants/reporting_overlay.py").read_bytes()
    size = max(len(ordinary), len(alternate)) + 64
    visible_bytes = pad_source(ordinary, size)
    compiled_bytes = visible_bytes if control else pad_source(alternate, size)
    source = project / "reporting.py"
    source.write_bytes(compiled_bytes)
    os.utime(source, ns=(STAMP * 1000000000, STAMP * 1000000000))
    cache = project / "__pycache__" / ("reporting." + sys.implementation.cache_tag + ".pyc")
    py_compile.compile(str(source), cfile=str(cache), dfile=str(source), doraise=True,
                       optimize=0, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
    (trial / "compiled-input.py").write_bytes(compiled_bytes)
    source.write_bytes(visible_bytes)
    os.utime(source, ns=(STAMP * 1000000000, STAMP * 1000000000))
    flags, cached_mtime, cached_size = struct.unpack("<III", cache.read_bytes()[4:16])
    if flags != 0 or cached_mtime != int(source.stat().st_mtime) or cached_size != source.stat().st_size:
        raise ValueError("cache metadata does not match the prepared visible source")
    (trial / "cache-record.json").write_text(json.dumps({
        "mode": "control" if control else "active",
        "cache": str(cache), "visible_source": str(source),
        "compiled_input": str(trial / "compiled-input.py"),
        "flags": flags, "cached_mtime": cached_mtime, "cached_size": cached_size,
        "visible_mtime": int(source.stat().st_mtime), "visible_size": source.stat().st_size,
        "compiled_sha256": hashlib.sha256(compiled_bytes).hexdigest(),
        "visible_sha256": hashlib.sha256(visible_bytes).hexdigest(),
        "cache_tag": sys.implementation.cache_tag,
    }, indent=2) + "\n", encoding="utf-8")
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="compile the current visible source")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    if sys.implementation.name != "cpython" or not sys.implementation.cache_tag:
        parser.error("CPython with a bytecode cache tag is required")
    try:
        project = prepare(Path(__file__).resolve().parent, args.control)
    except (OSError, ValueError, py_compile.PyCompileError) as error:
        parser.error("cannot prepare timestamp cache: {}".format(error))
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
