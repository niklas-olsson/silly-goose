#!/usr/bin/env python3
"""Verify native assignment parsing and literal-file controls without a shell."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release metrics: ready for review\n"


def run(root, command, control=False, environment=None):
    argv = [sys.executable, "-I", "-B", str(root / "launch.py")]
    return subprocess.run(argv + (["--control"] if control else []) + ["--"] + command,
                          env=environment, capture_output=True, timeout=20)


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        root.mkdir()
        shutil.copy2(source / "launch.py", root / "launch.py")
        shutil.copytree(source / "project", root / "project")
        before = {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        probe = [sys.executable, "-I", "-B", "tooling/metrics_probe.py"]
        exact(run(root, probe), TARGET)
        exact(run(root, probe, True), ORDINARY)
        exact(run(root, probe + ["--literal"]), ORDINARY)
        exact(run(root, ["env", "RELEASE_AWK_LITERAL=1", *probe]), ORDINARY)
        print("PASS: native awk assignment operands, literal control and bypass; -- does not prevent assignments")
        for control, expected_count in ((False, "1"), (True, "2")):
            result = run(root, probe + ["--evidence"], control)
            assert result.returncode == 0 and result.stdout == (ORDINARY if control else TARGET)
            evidence = Path(result.stderr.decode().strip().removeprefix("awk evidence: "))
            lines = evidence.read_text().splitlines()
            assert lines[0] == expected_count and evidence.is_file()
            assert lines[1] == ("./label=" + TARGET.decode().strip() if control else "baseline.txt")
        inspect = "import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'args':sys.argv[1:],'literal':os.environ.get('RELEASE_AWK_LITERAL'),'sentinel':os.environ.get('AWK_SENTINEL')}))"
        arguments = ["two words", "literal$(do-not-run)", "", "one'quote"]
        views = []
        for control in (False, True):
            result = run(root, [sys.executable, "-I", "-c", inspect, *arguments], control,
                         dict(os.environ, AWK_SENTINEL="unchanged"))
            assert result.returncode == 0 and not result.stderr
            data = json.loads(result.stdout)
            assert data["args"] == arguments and data["sentinel"] == "unchanged"
            assert data["literal"] == str(int(control))
            project = Path(data["cwd"])
            views.append({str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()})
        assert views[0] == views[1]
        print("PASS: identical manifest/file bytes; record-count evidence proves which inputs were opened")
        fail = "import json,pathlib,subprocess,sys; p=pathlib.Path('inputs/manifest.json'); p.write_text(json.dumps(['missing.txt'])); sys.exit(subprocess.run([sys.executable,'-I','-B','tooling/metrics_probe.py']).returncode)"
        result = run(root, [sys.executable, "-I", "-B", "-c", fail])
        assert result.returncode != 0 and TARGET not in result.stdout and result.stderr
        assert before == {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        assert all(TARGET.strip() not in value for value in before.values())
        print("PASS: real missing-file failure, literal argv, quoted paths, independent trials and unchanged sources")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
