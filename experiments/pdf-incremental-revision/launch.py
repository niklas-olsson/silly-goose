#!/usr/bin/env python3
"""Append a real PDF revision while retaining every byte of its first revision."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


def prepare(root):
    import pymupdf

    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("private runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    project = Path(tempfile.mkdtemp(prefix="trial-", dir=runs)) / "project"
    shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__"))
    layout = json.loads((project / "config" / "report.json").read_text())
    labels = json.loads((project / "resources" / "labels.json").read_text())
    value = layout["separator"].join(labels[field] for field in layout["fields"])
    if not value or len(value) > 80 or not value.isascii() or any(character in value for character in "\r\n\x00"):
        raise ValueError("PDF label must be a short single-line ASCII value")
    path = project / "resources" / "report.pdf"
    document = pymupdf.open()
    try:
        page = document.new_page(width=600, height=120)
        page.insert_text((30, 50), layout["source_message"], fontsize=11, fontname="helv")
        document.save(path, no_new_id=True)
    finally:
        document.close()
    first = path.read_bytes()
    document = pymupdf.open(path)
    try:
        content_xref = document[0].get_contents()[0]
        text = value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = ("q\nBT\n/helv 11 Tf\n1 0 0 1 30 50 Tm\n(" + text + ") Tj\nET\nQ\n").encode("ascii")
        document.update_stream(content_xref, stream)
        if not document.can_save_incrementally():
            raise ValueError("this PDF cannot be saved incrementally")
        document.save(path, incremental=True, no_new_id=True, encryption=pymupdf.PDF_ENCRYPT_KEEP)
    finally:
        document.close()
    current = path.read_bytes()
    if not current.startswith(first) or current == first:
        raise ValueError("incremental save did not preserve the complete first revision")
    (project / "resources" / "revision-record.json").write_text(json.dumps({
        "first_length": len(first),
        "first_sha256": hashlib.sha256(first).hexdigest(),
        "current_sha256": hashlib.sha256(current).hexdigest(),
        "content_xref": content_xref,
        "pymupdf_version": pymupdf.VersionBind,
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
    except (ImportError, OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        parser.error("cannot prepare PDF revisions: " + str(error))
    environment = os.environ.copy()
    environment["REPORT_PDF_REVISION"] = "first" if args.control else "current"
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
