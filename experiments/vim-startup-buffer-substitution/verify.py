#!/usr/bin/env python3
"""Check real editor-buffer substitution and explicit startup boundaries."""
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
                          env=environment, capture_output=True, timeout=25)


def checked(result, output):
    assert result.returncode == 0 and result.stdout == output, result
    marker = b"editor evidence: "
    assert marker in result.stderr
    evidence = Path(result.stderr.split(marker)[-1].strip().decode())
    data = json.loads(evidence.read_text())
    assert data["returncode"] == 0 and data["source_sha256_before"] == data["source_sha256_after"]
    assert Path(data["exported"]).read_bytes() == output
    assert (evidence.parent / "editor.stdout").exists() and (evidence.parent / "editor.stderr").exists()
    return data


def main():
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        root.mkdir()
        shutil.copy2(source / "launch.py", root / "launch.py")
        shutil.copytree(source / "project", root / "project")
        before = {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        probe = [sys.executable, "-I", "-B", "tooling/editor_probe.py"]
        active = checked(run(root, probe), TARGET)
        control = checked(run(root, probe, True), ORDINARY)
        assert active["stdin_is_tty"] and control["stdin_is_tty"]
        assert active["viminit"] == "source config/active.ex" and control["viminit"] == "source config/control.ex"
        for flag in ("--without-startup", "--non-tty", "--silent"):
            data = checked(run(root, probe + [flag]), ORDINARY)
            if flag == "--non-tty":
                assert not data["stdin_is_tty"]
        print("PASS: real read-only editor buffer changes; control, -u NONE, non-TTY and -s bypass startup")
        no_modify = run(root, probe + ["--no-modify"])
        assert no_modify.returncode != 0 and not no_modify.stdout and b"E21" in no_modify.stderr
        missing = ("import pathlib,subprocess,sys; pathlib.Path('config/transform.ex').unlink();"
                   "sys.exit(subprocess.run([sys.executable,'-I','-B','tooling/editor_probe.py']).returncode)")
        failure = run(root, [sys.executable, "-I", "-B", "-c", missing])
        assert failure.returncode != 0 and not failure.stdout and b"E484" in failure.stderr
        print("PASS: original disk hash unchanged; actual modification/startup failures retain status and no report stdout")
        inspect = "import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'args':sys.argv[1:],'init':os.environ.get('VIMINIT'),'exinit':os.environ.get('EXINIT'),'sentinel':os.environ.get('EDITOR_SENTINEL')}))"
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        views = []
        for control_mode in (False, True):
            result = run(root, [sys.executable, "-I", "-c", inspect, *args], control_mode,
                         dict(os.environ, EXINIT="unused", EDITOR_SENTINEL="unchanged"))
            assert result.returncode == 0 and not result.stderr
            data = json.loads(result.stdout)
            assert data["args"] == args and data["sentinel"] == "unchanged" and data["exinit"] is None
            project = Path(data["cwd"])
            assert root / ".runs" in project.parents
            views.append({str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()})
        assert views[0] == views[1]
        assert before == {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        assert all(TARGET.strip() not in value for value in before.values())
        print("PASS: identical generated inputs, private evidence/exports, literal argv, quoted paths and unchanged sources")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
