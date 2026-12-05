#!/usr/bin/env python3
"""Verify same-message policy disagreement and explicit duplicate-header rejection."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release summary: ready for review\n"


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
        probe = [sys.executable, "-I", "-B", "tooling/subject_probe.py"]
        exact(run(root, probe), TARGET)
        exact(run(root, probe, True), ORDINARY)
        exact(run(root, probe + ["--policy", "first"]), ORDINARY)
        exact(run(root, probe + ["--policy", "last"], True), TARGET)
        exact(run(root, probe + ["--policy", "native-index"]), ORDINARY)
        print("PASS: explicit first/last application policies differ; observed native indexing selects the first on this runtime")
        active_raw = run(root, probe + ["--raw"])
        assert active_raw.returncode == 0 and not active_raw.stderr
        exact(run(root, probe + ["--raw"], True), active_raw.stdout)
        assert active_raw.stdout.count(b"Subject: ") == 2
        for control in (False, True):
            exact(run(root, probe + ["--body"], control), before["resources/body.txt"])
            result = run(root, probe + ["--evidence"], control)
            assert result.returncode == 0 and not result.stderr
            data = json.loads(result.stdout)
            assert data["subject_count"] == 2 and data["subjects"] == [ORDINARY.decode().strip(), TARGET.decode().strip()]
            assert data["native_index"] == ORDINARY.decode().strip()
            assert data["parser_defects"] == [] and data["subject_defects"] == [[], []]
            rejected = run(root, probe + ["--policy", "reject"], control)
            assert rejected.returncode == 2 and not rejected.stdout and b"exactly one Subject" in rejected.stderr
        assignment = ("from email import policy; from email.parser import BytesParser; from pathlib import Path; "
                      "m=BytesParser(policy=policy.default).parsebytes(Path('messages/report.eml').read_bytes()); "
                      "m['Subject']='another subject'")
        rejected = run(root, [sys.executable, "-I", "-B", "-c", assignment])
        assert rejected.returncode != 0 and not rejected.stdout and b"ValueError" in rejected.stderr and b"at most 1 Subject" in rejected.stderr
        print("PASS: byte-identical raw input and body; get_all/count rejection catches duplicates absent from parser defects")
        single = ("import pathlib,subprocess,sys; p=pathlib.Path('messages/single.eml'); "
                  "p.write_bytes(b'Subject: single ordinary subject\\r\\n\\r\\nbody\\n'); "
                  "sys.exit(subprocess.run([sys.executable,'-I','-B','tooling/subject_probe.py','--file',str(p),'--policy','reject']).returncode)")
        exact(run(root, [sys.executable, "-I", "-B", "-c", single]), b"single ordinary subject\n")
        missing = run(root, probe + ["--file", "messages/absent.eml"])
        assert missing.returncode == 2 and not missing.stdout and missing.stderr
        inspect = "import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'args':sys.argv[1:],'policy':os.environ.get('RELEASE_SUBJECT_POLICY'),'sentinel':os.environ.get('HEADER_SENTINEL')}))"
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        views = []
        for control in (False, True):
            result = run(root, [sys.executable, "-I", "-c", inspect, *args], control, dict(os.environ, HEADER_SENTINEL="unchanged"))
            assert result.returncode == 0 and not result.stderr
            data = json.loads(result.stdout)
            assert data["args"] == args and data["sentinel"] == "unchanged"
            assert data["policy"] == ("first" if control else "last")
            project = Path(data["cwd"])
            assert root / ".runs" in project.parents
            views.append({str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()})
        assert views[0] == views[1]
        assert before == {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        assert all(TARGET.strip() not in value for value in before.values())
        print("PASS: single-header rejection policy succeeds; real file failure, argv/paths and unchanged sources")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
