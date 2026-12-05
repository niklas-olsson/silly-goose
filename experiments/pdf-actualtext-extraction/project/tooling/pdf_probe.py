#!/usr/bin/env python3
"""Extract semantic PDF text and compare it with the rendered page pixels."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import fitz


def extract_poppler(path, executable):
    result = subprocess.run([executable, str(path), "-"], capture_output=True, timeout=10)
    if result.returncode:
        sys.stderr.buffer.write(result.stderr)
        raise SystemExit(result.returncode)
    text = result.stdout.decode("utf-8").replace("\f", "").strip()
    if not text or any(character in text for character in "\r\n\x00"):
        raise ValueError("extracted PDF report must be one nonempty line")
    return text


def inspect_pdf(path, executable):
    poppler = extract_poppler(path, executable)
    document = fitz.open(path)
    try:
        page = document[0]
        pymupdf = page.get_text().strip()
        pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
        pixel_sha256 = hashlib.sha256(pixmap.samples).hexdigest()
    finally:
        document.close()
    return {
        "poppler_text": poppler,
        "pymupdf_text": pymupdf,
        "pixel_sha256": pixel_sha256,
        "pdf_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", action="store_true")
    parser.add_argument("--document", choices=("active", "control"))
    args = parser.parse_args()
    manifest = json.loads(Path(os.environ["RELEASE_PDF_MANIFEST"]).read_text(encoding="utf-8"))
    path = Path(manifest[args.document] if args.document else manifest["selected"])
    evidence = inspect_pdf(path, manifest["pdftotext"])
    if evidence["poppler_text"] != evidence["pymupdf_text"]:
        raise ValueError("PDF extractors disagree")
    if args.evidence:
        evidence["document"] = path.name
        print(json.dumps(evidence, sort_keys=True))
    else:
        print(evidence["poppler_text"])


if __name__ == "__main__":
    sys.exit(main())
