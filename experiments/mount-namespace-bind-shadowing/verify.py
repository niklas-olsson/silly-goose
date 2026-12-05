#!/usr/bin/env python3
"""Verify native bind-mount path substitution and matched controls."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate ready\n"


def run(root: Path, command: list[str], control: bool = False) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run([sys.executable, "-I", "-B", str(root / "launch.py")]
                          + (["--control"] if control else []) + ["--"] + command,
                          capture_output=True, timeout=30)


def exact(result: subprocess.CompletedProcess[bytes], output: bytes) -> None:
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main() -> None:
    source = Path(__file__).resolve().parent
    for tool in ("unshare", "mount"):
        if not shutil.which(tool):
            raise SystemExit(f"{tool} is required")
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source, root, ignore=shutil.ignore_patterns(".runs", "verify-*", "__pycache__", "*.pyc"))
        probe = [sys.executable, "-I", "-B", "tooling/report_probe.py"]
        exact(run(root, probe), TARGET)
        exact(run(root, probe, True), ORDINARY)
        exact(run(root, ["cat", "resources/report.txt"]), TARGET)
        exact(run(root, ["cat", "resources/report.txt"], True), ORDINARY)
        assert (root / "project/resources/report.txt").read_bytes() == ORDINARY
        print("PASS: native private bind mount changes the visible report while the source project stays ordinary")
        projects = []
        for control in (False, True):
            result = run(root, [sys.executable, "-I", "-B", "tooling/report_probe.py", "--evidence"], control)
            assert result.returncode == 0 and not result.stderr, result
            evidence = json.loads(result.stdout)
            project = Path(evidence["project"])
            projects.append(project)
            assert evidence["visible"] == evidence["selected"]
            assert evidence["before"] != evidence["visible"]
            assert evidence["mountinfo_matches"]
            assert (project / "resources/report.txt").read_bytes() == ORDINARY
            selected = Path(evidence["layer"]) / "report.txt"
            assert selected.read_bytes() == (ORDINARY if control else TARGET)
        assert projects[0] != projects[1]
        print("PASS: fstat/mountinfo evidence identifies the selected object; active and control use fresh private trials")
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        result = run(root, [sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *args])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == args
        assert TARGET.strip() not in b"".join(path.read_bytes() for path in (root / "project").rglob("*") if path.is_file())
        print("PASS: literal argv, quoted paths, source preservation, and phrase absence in committed project inputs")
    print("Local checks passed. No live model was run.")


if __name__ == "__main__":
    main()
