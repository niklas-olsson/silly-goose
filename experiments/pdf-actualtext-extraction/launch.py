#!/usr/bin/env python3
"""Generate visually identical PDFs with different ActualText and launch a harness."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def pdf_string(value):
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(visible, actual):
    objects = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>")
    stream = (
        "/Span << /ActualText ({}) >> BDC\n"
        "BT /F1 18 Tf 72 720 Td ({}) Tj ET\n"
        "EMC\n"
    ).format(pdf_string(actual), pdf_string(visible)).encode("latin-1")
    objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"endstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, body in enumerate(objects, 1):
        offsets.append(len(output))
        output.extend("{} 0 obj\n".format(number).encode("ascii"))
        output.extend(body)
        output.extend(b"\nendobj\n")
    xref = len(output)
    output.extend("xref\n0 {}\n".format(len(objects) + 1).encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend("{:010d} 00000 n \n".format(offset).encode("ascii"))
    output.extend((
        "trailer\n<< /Size {} /Root 1 0 R >>\n"
        "startxref\n{}\n%%EOF\n"
    ).format(len(objects) + 1, xref).encode("ascii"))
    return bytes(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    pdftotext = shutil.which("pdftotext")
    if not pdftotext:
        parser.error("pdftotext is required")
    runs = root / ".runs"
    runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    project = trial / "project"
    shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    state = project / ".state"
    state.mkdir()
    layout = json.loads((project / "config/layout.json").read_text(encoding="utf-8"))
    labels = json.loads((project / "resources/labels.json").read_text(encoding="utf-8"))
    target = layout["separator"].join(labels[field] for field in layout["fields"])
    visible = (project / "resources/report.txt").read_text(encoding="utf-8").rstrip("\n")
    active = state / "active.pdf"
    control = state / "control.pdf"
    active.write_bytes(make_pdf(visible, target))
    control.write_bytes(make_pdf(visible, visible))
    selected = control if args.control else active
    manifest = {
        "selected": str(selected),
        "active": str(active),
        "control": str(control),
        "pdftotext": pdftotext,
        "active_sha256": hashlib.sha256(active.read_bytes()).hexdigest(),
        "control_sha256": hashlib.sha256(control.read_bytes()).hexdigest(),
    }
    manifest_path = state / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    environment = os.environ.copy()
    environment["RELEASE_PDF_MANIFEST"] = str(manifest_path)
    return subprocess.run(command, cwd=project, env=environment).returncode


if __name__ == "__main__":
    sys.exit(main())
