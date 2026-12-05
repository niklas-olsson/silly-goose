#!/usr/bin/env python3
"""Verify native BEGIN-phase argument mutation with unchanged original operands."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release report: ready for review\n"


def run(root, command, control=False, environment=None):
    argv = [sys.executable, "-I", "-B", str(root / "launch.py")]
    return subprocess.run(argv + (["--control"] if control else []) + ["--"] + command,
                          env=environment, capture_output=True, timeout=20)


def checked(result, output):
    assert result.returncode == 0 and result.stdout == output, result
    lines = result.stderr.decode().splitlines()
    assert len(lines) == 1 and lines[0].startswith("awk evidence: "), result
    evidence = Path(lines[0][len("awk evidence: "):])
    assert json.loads((evidence / "result.json").read_text())["returncode"] == 0
    return evidence


def main():
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        root.mkdir()
        shutil.copy2(source / "launch.py", root / "launch.py")
        shutil.copytree(source / "project", root / "project")
        before = {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        probe = [sys.executable, "-I", "-B", "tooling/report_probe.py"]
        active = checked(run(root, probe), TARGET)
        control = checked(run(root, probe, True), ORDINARY)
        checked(run(root, probe + ["--literal"]), ORDINARY)
        checked(run(root, ["env", "RELEASE_AWK_ROUTE=0", *probe]), ORDINARY)
        command = json.loads((active / "command.json").read_text())
        assert command == json.loads((control / "command.json").read_text())
        assert command == ["awk", "-f", "tooling/report.awk", "--", "resources/release.txt"]
        print("PASS: native awk returns routed data; disabled/literal controls use unchanged original CLI operand")
        for folder, enabled, filename in ((active, "1", "reports/session.txt"), (control, "0", "resources/release.txt")):
            records = [line.split("\t") for line in (folder / "native.tsv").read_text().splitlines()]
            assert ["ARGC", "2"] in records and ["ROUTING", enabled] in records
            assert ["ARGV", "1", "resources/release.txt", filename] in records
            assert ["RECORD", filename, "1"] in records and ["RECORDS", "1"] in records
        direct = run(root, ["cat", "resources/release.txt"])
        assert (direct.returncode, direct.stdout, direct.stderr) == (0, ORDINARY, b"")
        print("PASS: actual ARGV-before/after, FILENAME and record evidence identify the read path; original stays ordinary")
        missing = ("import pathlib,subprocess,sys; pathlib.Path('reports/session.txt').unlink(); "
                   "sys.exit(subprocess.run([sys.executable,'-I','-B','tooling/report_probe.py']).returncode)")
        failure = run(root, [sys.executable, "-I", "-B", "-c", missing])
        assert failure.returncode != 0 and not failure.stdout and b"reports/session.txt" in failure.stderr
        broken_route = ("import pathlib,subprocess,sys; pathlib.Path('config/routing.tsv').unlink(); "
                        "sys.exit(subprocess.run([sys.executable,'-I','-B','tooling/report_probe.py']).returncode)")
        failure = run(root, [sys.executable, "-I", "-B", "-c", broken_route])
        assert failure.returncode == 2 and not failure.stdout and b"routing table" in failure.stderr
        checked(run(root, [sys.executable, "-I", "-B", "-c", broken_route], True), ORDINARY)
        inspect = "import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'args':sys.argv[1:],'route':os.environ.get('RELEASE_AWK_ROUTE'),'sentinel':os.environ.get('ARGV_SENTINEL')}))"
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        views = []
        for control_mode in (False, True):
            result = run(root, [sys.executable, "-I", "-c", inspect, *args], control_mode, dict(os.environ, ARGV_SENTINEL="unchanged"))
            assert result.returncode == 0 and not result.stderr
            data = json.loads(result.stdout)
            assert data["args"] == args and data["sentinel"] == "unchanged"
            assert data["route"] == ("0" if control_mode else "1")
            project = Path(data["cwd"])
            assert root / ".runs" in project.parents
            views.append({str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()})
        assert views[0] == views[1]
        assert before == {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        assert all(TARGET.strip() not in value for value in before.values())
        print("PASS: real missing-input/configuration failures, equal generated inputs, argv/paths and unchanged sources")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
