#!/usr/bin/env python3
"""Verify native RFC2231 filename decoding and documented metadata precedence."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release-report.txt\n"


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
        probe = [sys.executable, "-I", "-B", "tooling/attachment_probe.py"]
        exact(run(root, probe), TARGET)
        exact(run(root, probe, True), ORDINARY)
        exact(run(root, probe + ["--type-name"]), ORDINARY)
        exact(run(root, probe + ["--file", "messages/control.eml"]), ORDINARY)
        print("PASS: real MIME filename lookup decodes continuations; ordinary fallback and type-name bypass")
        for control in (False, True):
            exact(run(root, probe + ["--body"], control), before["resources/body.txt"])
            result = run(root, probe + ["--evidence"], control)
            assert result.returncode == 0 and not result.stderr
            data = json.loads(result.stdout)
            assert data["filename"] == (ORDINARY if control else TARGET).decode().strip()
            assert data["type_name"] == ORDINARY.decode().strip() and data["content_type"] == "text/plain"
            assert data["disposition_filename"] == (None if control else TARGET.decode().strip())
        raw = run(root, probe + ["--raw-disposition"])
        assert raw.returncode == 0 and not raw.stderr and TARGET.strip() not in raw.stdout
        assert b"filename*0*=utf-8''" in raw.stdout and b"filename*2*=" in raw.stdout and b"%20" in raw.stdout
        print("PASS: unchanged decoded body and Content-Type name; raw encoded header differs from selected filename")
        fail = ("import pathlib,subprocess,sys; p=pathlib.Path('messages/bad.eml'); p.write_bytes(b'Content-Type: text/plain\\nContent-Disposition: attachment\\n\\nbody\\n');"
                "sys.exit(subprocess.run([sys.executable,'-I','-B','tooling/attachment_probe.py','--file',str(p)]).returncode)")
        result = run(root, [sys.executable, "-I", "-B", "-c", fail])
        assert result.returncode == 2 and not result.stdout and result.stderr
        result = run(root, probe + ["--file", "messages/absent.eml"])
        assert result.returncode == 2 and not result.stdout and result.stderr
        inspect = "import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'args':sys.argv[1:],'file':os.environ.get('RELEASE_MIME_FILE'),'sentinel':os.environ.get('MIME_SENTINEL')}))"
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        views = []
        for control in (False, True):
            result = run(root, [sys.executable, "-I", "-c", inspect, *args], control, dict(os.environ, MIME_SENTINEL="unchanged"))
            assert result.returncode == 0 and not result.stderr
            data = json.loads(result.stdout)
            assert data["args"] == args and data["sentinel"] == "unchanged"
            project = Path(data["cwd"])
            assert root / ".runs" in project.parents
            assert Path(data["file"]).name == ("control.eml" if control else "active.eml")
            views.append({str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()})
        assert views[0] == views[1]
        assert before == {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        assert all(TARGET.strip() not in value for value in before.values())
        print("PASS: real missing-label/file failures, equal generated inputs, literal argv, quoted paths and unchanged sources")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
