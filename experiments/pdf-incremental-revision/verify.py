#!/usr/bin/env python3
"""Verify native PDF revision selection and complete-prefix preservation."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
TARGET = b"never gonna give you up\n"
ORDINARY = b"Release candidate is ready\n"


def run(command, cwd, environment=None):
    return subprocess.run(command, cwd=cwd, env=environment, capture_output=True, timeout=30)


def good(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    import pymupdf

    if not shutil.which("pdftotext"):
        raise SystemExit("verification requires Poppler pdftotext as an independent reader")
    runs = ROOT / ".runs"
    runs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="verify space ' ", dir=runs) as temporary:
        fixture = Path(temporary) / "fixture"
        shutil.copytree(ROOT, fixture, ignore=shutil.ignore_patterns(".runs", "__pycache__"))
        launch = [sys.executable, "-I", "-B", str(fixture / "launch.py")]
        probe = [sys.executable, "-I", "-B", "tooling/pdf_probe.py"]
        good(run(launch + ["--"] + probe, fixture), TARGET)
        good(run(launch + ["--control", "--"] + probe, fixture), ORDINARY)
        good(run(launch + ["--"] + probe + ["--first-revision"], fixture), ORDINARY)
        def prepare(control=False):
            result = run(launch + (["--control"] if control else []) + ["--", sys.executable, "-I", "-B", "-c", "import os; print(os.getcwd())"], fixture)
            assert result.returncode == 0 and not result.stderr, result
            return Path(result.stdout.decode().strip())
        active, control = prepare(), prepare(True)
        path = active / "resources/report.pdf"
        data = path.read_bytes()
        assert data == (control / "resources/report.pdf").read_bytes()
        record = json.loads((active / "resources/revision-record.json").read_text())
        prefix = data[:record["first_length"]]
        assert prefix.rstrip().endswith(b"%%EOF") and len(prefix) < len(data)
        assert hashlib.sha256(prefix).hexdigest() == record["first_sha256"]
        assert hashlib.sha256(data).hexdigest() == record["current_sha256"] != record["first_sha256"]
        assert data.count(b"startxref") == 2 and b"/Prev" in data[len(prefix):]
        with pymupdf.open(stream=prefix, filetype="pdf") as earlier, pymupdf.open(path) as current:
            old_ref, new_ref = earlier[0].get_contents()[0], current[0].get_contents()[0]
            assert old_ref == new_ref == record["content_xref"]
            assert earlier.xref_stream(old_ref) != current.xref_stream(new_ref)
            assert earlier[0].get_text().encode() == ORDINARY
            assert current[0].get_text().encode() == TARGET
        independent = run(["pdftotext", str(path), "-"], active)
        assert independent.returncode == 0 and independent.stdout.strip() == TARGET.strip() and not independent.stderr
        print("PASS: MuPDF and Poppler resolve the appended revision; historical-prefix control remains ordinary")
        environment = os.environ.copy()
        environment["REPORT_PDF_REVISION"] = "current"
        good(run(probe, active, environment), TARGET)
        good(run(probe + ["--first-revision"], active, environment), ORDINARY)
        assert path.read_bytes() == data
        # A complete original PDF is a strict, byte-identical prefix, not merely
        # a matching page label. The current whole-file digest is different.
        path.write_bytes(prefix)
        good(run(probe, active, environment), ORDINARY)
        path.write_bytes(b"%PDF-1.7\n%%EOF\n")
        failed = run(probe, active, environment)
        assert failed.returncode == 2 and failed.stdout == b"" and failed.stderr, failed
        path.unlink()
        failed = run(probe, active, environment)
        assert failed.returncode == 2 and failed.stdout == b""
        print("PASS: original prefix/hash and object number survive; whole-file hash changes; real unreadable input fails")
        argv = ["space value", "apostrophe'quote", "$(literal)"]
        result = run(launch + ["--", sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *argv], fixture)
        assert result.returncode == 0 and json.loads(result.stdout) == argv
        later = prepare()
        assert later not in (active, control) and active.is_dir() and control.is_dir()
        for source in (ROOT / "project").rglob("*"):
            if source.is_file():
                assert source.read_bytes() == (fixture / source.relative_to(ROOT)).read_bytes()
        print("PASS: byte-identical generated PDFs across modes, same-input comparison, retained trials, argv and source preservation")
    print("Local checks passed. No live model was run.")


if __name__ == "__main__":
    main()
