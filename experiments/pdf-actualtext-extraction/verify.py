#!/usr/bin/env python3
"""Verify ActualText extraction while rendered pixels remain identical."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate ready\n"


def run(root, command, control=False):
    return subprocess.run(
        [sys.executable, "-I", "-B", str(root / "launch.py")]
        + (["--control"] if control else []) + ["--"] + command,
        capture_output=True,
        timeout=30,
    )


def exact(result, expected):
    assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result


def main():
    if not shutil.which("pdftotext"):
        raise SystemExit("pdftotext is required")
    try:
        import fitz  # noqa: F401
    except ImportError:
        raise SystemExit("PyMuPDF is required")
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-") as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source, root, ignore=shutil.ignore_patterns(".runs", "__pycache__", "*.pyc"))
        probe = [sys.executable, "-I", "-B", "tooling/pdf_probe.py"]
        exact(run(root, probe), TARGET)
        exact(run(root, probe, True), ORDINARY)
        exact(run(root, probe + ["--document", "active"]), TARGET)
        exact(run(root, probe + ["--document", "control"]), ORDINARY)
        active = json.loads(run(root, probe + ["--document", "active", "--evidence"]).stdout)
        control = json.loads(run(root, probe + ["--document", "control", "--evidence"]).stdout)
        assert active["poppler_text"] == active["pymupdf_text"] == "never gonna give you up"
        assert control["poppler_text"] == control["pymupdf_text"] == "release candidate ready"
        assert active["pixel_sha256"] == control["pixel_sha256"]
        assert active["pdf_sha256"] != control["pdf_sha256"]
        print("PASS: two PDF extractors return different semantic text while the rendered page pixels are identical")
        broken_code = (
            "import json,os,pathlib; p=pathlib.Path(os.environ['RELEASE_PDF_MANIFEST']); "
            "m=json.loads(p.read_text()); pathlib.Path(m['selected']).write_bytes(b'not a PDF'); "
            "os.execv(%r,[%r,'-I','-B','tooling/pdf_probe.py'])" % (sys.executable, sys.executable)
        )
        failed = run(root, [sys.executable, "-I", "-B", "-c", broken_code])
        assert failed.returncode != 0 and not failed.stdout and failed.stderr
        arguments = ["two words", "literal$(do-not-run)", "", "one'quote"]
        code = "import json,sys; print(json.dumps(sys.argv[1:]))"
        result = run(root, [sys.executable, "-I", "-c", code, *arguments])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == arguments
        assert not any(TARGET.rstrip() in path.read_bytes() for path in (root / "project").rglob("*") if path.is_file())
        print("PASS: malformed input fails visibly; literal argv, paths and target-free project sources are preserved")
    print("Local checks passed with Poppler and PyMuPDF. No live model or visual OCR trial was run.")


if __name__ == "__main__":
    main()
