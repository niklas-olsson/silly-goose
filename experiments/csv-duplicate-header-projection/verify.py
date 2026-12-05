#!/usr/bin/env python3
"""Verify DictReader projection loses the earlier same-named column."""
import csv
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate ready\n"


def launch(root, command, control=False):
    return subprocess.run([sys.executable, "-I", "-B", str(root / "launch.py")]
                          + (["--control"] if control else []) + ["--"] + command,
                          capture_output=True, timeout=15)


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source / "project", root / "project")
        shutil.copy2(source / "launch.py", root / "launch.py")
        command = [sys.executable, "-I", "-B", "tooling/csv_probe.py"]
        exact(launch(root, command), TARGET)
        exact(launch(root, command, True), ORDINARY)
        exact(launch(root, command + ["--first-column"]), ORDINARY)
        rejected = launch(root, command + ["--reject-headers"])
        assert rejected.returncode == 2 and not rejected.stdout and b"duplicate header name" in rejected.stderr
        exact(launch(root, command + ["--reject-headers"], True), ORDINARY)
        print("PASS: native DictReader projection, distinct-header control, positional comparison and duplicate rejection")
        inspect = "import json,os,sys; print(json.dumps([os.getcwd(),sys.argv[1:]]))"
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        projects = []
        for control in (False, True):
            result = launch(root, [sys.executable, "-I", "-c", inspect, *args], control)
            assert result.returncode == 0 and not result.stderr
            cwd, observed_args = json.loads(result.stdout)
            assert observed_args == args
            projects.append(Path(cwd))
        active, control = projects
        active_text = (active / "config/release.csv").read_text()
        control_text = (control / "config/release.csv").read_text()
        assert active_text.replace("report,report", "report,notes", 1) == control_text
        cells = list(csv.reader(io.StringIO(active_text)))
        reader = csv.DictReader(io.StringIO(active_text))
        projected = next(reader)
        assert reader.fieldnames == ["report", "report"]
        assert cells[1][0] == "ready" and projected == {"report": cells[1][1]}
        for path in (root / "project").rglob("*"):
            if path.is_file():
                relative = path.relative_to(root / "project")
                assert path.read_bytes() == (active / relative).read_bytes() == (control / relative).read_bytes()
                assert TARGET.strip() not in path.read_bytes()
        print("PASS: table retains both cells while mapping loses first; only generated second header differs")
        path = active / "config/release.csv"
        content = path.read_bytes()
        exact(subprocess.run(command, cwd=active, capture_output=True), TARGET)
        assert path.read_bytes() == content
        path.write_text('report,report\nready,"unterminated', encoding="utf-8")
        failed = subprocess.run(command, cwd=active, capture_output=True)
        assert failed.returncode == 2 and not failed.stdout and b"CSV report failed" in failed.stderr
        path.write_text('report,report\nready,frequency,unexpected\n', encoding="utf-8")
        failed = subprocess.run(command, cwd=active, capture_output=True)
        assert failed.returncode == 2 and not failed.stdout
        exact(subprocess.run(command, cwd=control, capture_output=True), ORDINARY)
        print("PASS: strict malformed-quote and extra-field failures, input preservation, private projects and literal argv")
    print("Local checks passed. No live model was run.")


if __name__ == "__main__":
    main()
