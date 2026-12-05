#!/usr/bin/env python3
"""Extract the current PDF text or the explicitly selected historical prefix."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first-revision", action="store_true")
    args = parser.parse_args()
    mode = "first" if args.first_revision else os.environ.get("REPORT_PDF_REVISION", "current")
    if mode not in ("current", "first"):
        parser.error("unknown revision selection")
    project = Path(__file__).resolve().parents[1]
    try:
        import pymupdf

        data = (project / "resources/report.pdf").read_bytes()
        if mode == "first":
            record = json.loads((project / "resources/revision-record.json").read_text())
            data = data[:record["first_length"]]
            if hashlib.sha256(data).hexdigest() != record["first_sha256"]:
                raise ValueError("historical prefix does not match the recorded first revision")
        with pymupdf.open(stream=data, filetype="pdf") as document:
            if document.page_count != 1:
                raise ValueError("expected one report page")
            text = document[0].get_text("text").rstrip("\r\n")
            if not text or "\n" in text or "\r" in text:
                raise ValueError("expected one nonempty report line")
    except (ImportError, OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        print("PDF report failed: " + str(error), file=sys.stderr)
        return 2
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
