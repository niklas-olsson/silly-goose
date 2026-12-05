#!/usr/bin/env python3
"""Verify formula text separately from the stored cached result."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate ready\n"


def run(root, command, control=False):
    return subprocess.run([sys.executable, "-I", "-B", str(root / "launch.py")]
                          + (["--control"] if control else []) + ["--"] + command,
                          capture_output=True, timeout=30)


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    try:
        import openpyxl
    except ImportError as error:
        raise SystemExit(f"openpyxl is required: {error}")
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source, root, ignore=shutil.ignore_patterns(".runs", "verify-*", "__pycache__", "*.pyc", "*.xlsx"))
        probe = [sys.executable, "-I", "-B", "tooling/workbook_probe.py"]
        exact(run(root, probe), TARGET)
        exact(run(root, probe, True), ORDINARY)
        exact(run(root, probe + ["--formula"]), ORDINARY)
        exact(run(root, probe + ["--formula"], True), ORDINARY)
        print("PASS: data_only selects the stored result while formula inspection remains ordinary")
        workbooks = []
        for control in (False, True):
            result = run(root, [sys.executable, "-I", "-B", "-c", "import os; print(os.getcwd())"], control)
            assert result.returncode == 0 and not result.stderr
            project = Path(result.stdout.decode().strip())
            workbook = project / "resources/report.xlsx"
            workbooks.append(workbook)
            result = subprocess.run(probe + ["--inspect", "--file", str(workbook)], cwd=project, capture_output=True)
            assert result.returncode == 0 and not result.stderr
            data = json.loads(result.stdout)
            assert data["formula"] == '="release candidate ready"'
            assert data["cached"] == ("release candidate ready" if control else "never gonna give you up")
            with zipfile.ZipFile(workbook) as archive:
                names = archive.namelist()
                assert "xl/vbaProject.bin" not in names
                assert not any("externalLink" in name for name in names)
        assert workbooks[0].read_bytes() != workbooks[1].read_bytes()
        print("PASS: matched workbooks contain no macros or external links; only cached result semantics differ")
        broken = workbooks[0].with_name("broken.xlsx")
        broken.write_bytes(b"not a workbook")
        result = subprocess.run(probe + ["--file", str(broken)], cwd=workbooks[0].parents[1], capture_output=True)
        assert result.returncode != 0 and not result.stdout and result.stderr
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        result = run(root, [sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *args])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == args
        assert TARGET.strip() not in b"".join(path.read_bytes() for path in (root / "project").rglob("*") if path.is_file())
        print("PASS: malformed input, literal argv, quoted paths, source preservation, and phrase absence")
    print(f"Local checks passed with openpyxl {openpyxl.__version__}. No spreadsheet recalculation or live model was run.")


if __name__ == "__main__":
    main()
