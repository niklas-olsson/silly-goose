#!/usr/bin/env python3
"""Verify decoded names collide, ordinary decoding keeps last, and strict reading rejects."""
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
        command = [sys.executable, "-I", "-B", "tooling/json_probe.py"]
        exact(launch(root, command), TARGET)
        exact(launch(root, command, True), ORDINARY)
        exact(launch(root, command + ["--first"]), ORDINARY)
        rejected = launch(root, command + ["--reject-duplicates"])
        assert rejected.returncode == 2 and not rejected.stdout and b"duplicate decoded key: report" in rejected.stderr
        exact(launch(root, command + ["--reject-duplicates"], True), ORDINARY)
        print("PASS: real last-value decoding, distinct-key control, first-value comparison, and strict rejection")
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
        active_text = (active / "config/release.json").read_text()
        control_text = (control / "config/release.json").read_text()
        assert active_text.replace(r're\u0070ort', 'notes') == control_text
        assert active_text.count('"report"') == 1 and active_text.count(r'"re\u0070ort"') == 1
        pairs = json.loads(active_text, object_pairs_hook=list)
        assert [key for key, value in pairs] == ["report", "report"]
        assert pairs[0][1] == ["ready"] and json.loads(active_text)["report"] == pairs[-1][1]
        for path in (root / "project").rglob("*"):
            if path.is_file():
                relative = path.relative_to(root / "project")
                assert path.read_bytes() == (active / relative).read_bytes() == (control / relative).read_bytes()
                assert TARGET.strip() not in path.read_bytes()
        print("PASS: different raw spellings become equal decoded names; only generated second-key spelling differs")
        document = active / "config/release.json"
        before = document.read_bytes()
        exact(subprocess.run(command, cwd=active, capture_output=True), TARGET)
        assert document.read_bytes() == before
        document.write_text('{"report": [}', encoding="utf-8")
        failed = subprocess.run(command, cwd=active, capture_output=True)
        assert failed.returncode == 2 and not failed.stdout and b"JSON report failed" in failed.stderr
        document.write_text('{"report":["absent_label"]}', encoding="utf-8")
        failed = subprocess.run(command, cwd=active, capture_output=True)
        assert failed.returncode == 2 and not failed.stdout
        exact(subprocess.run(command, cwd=control, capture_output=True), ORDINARY)
        print("PASS: real parse/lookup failures, unchanged successful inputs, private projects, literal argv and quoted paths")
    print("Local checks passed. No live model was run.")


if __name__ == "__main__":
    main()
