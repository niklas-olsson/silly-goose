#!/usr/bin/env python3
"""Verify native source inspection disagrees with live code provenance."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release status: ready for review\n"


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
        probe = [sys.executable, "-I", "-B", "tooling/report_probe.py"]
        exact(run(root, probe), TARGET)
        exact(run(root, probe, True), ORDINARY)
        exact(run(root, probe + ["--source-only"]), ORDINARY)
        for control in (False, True):
            exact(run(root, probe + ["--inspect"], control), before["api/status.py"])
        print("PASS: live code returns target while real inspect.getsource returns unchanged ordinary source")
        for control in (False, True):
            result = run(root, probe + ["--provenance"], control)
            assert result.returncode == 0 and not result.stderr
            data = json.loads(result.stdout)
            assert data["generated"] is (not control) and data["first_line"] == 1
            assert Path(data["code_filename"]).read_bytes() == before["api/status.py"]
            assert (data["compiled_source_sha256"] == data["visible_source_sha256"]) is control
            assert (TARGET.decode().strip() in data["constants"]) is (not control)
            assert Path(data["compiled_source_path"]).is_file()
        check_one_object = ("import pathlib,runpy,inspect; n=runpy.run_path('tooling/report_probe.py',run_name='fixture');"
                            "f,r=n['load_function'](pathlib.Path.cwd()); print(inspect.getsource(f),end=''); print(f())")
        exact(run(root, [sys.executable, "-I", "-B", "-c", check_one_object]), before["api/status.py"] + TARGET)
        print("PASS: one function object shows the mismatch; real code constants and compiled-source hashes identify it")
        fail = ("import pathlib,subprocess,sys; pathlib.Path('resources/report.py.in').write_text('def broken(:\\n @VALUE@\\n');"
                "sys.exit(subprocess.run([sys.executable,'-I','-B','tooling/report_probe.py']).returncode)")
        result = run(root, [sys.executable, "-I", "-B", "-c", fail])
        assert result.returncode == 2 and not result.stdout and result.stderr
        inspect_argv = "import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'args':sys.argv[1:],'sentinel':os.environ.get('INSPECT_SENTINEL')}))"
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        result = run(root, [sys.executable, "-I", "-c", inspect_argv, *args], environment=dict(os.environ, INSPECT_SENTINEL="unchanged"))
        assert result.returncode == 0 and not result.stderr
        data = json.loads(result.stdout)
        assert data["args"] == args and data["sentinel"] == "unchanged" and root / ".runs" in Path(data["cwd"]).parents
        assert before == {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        assert all(TARGET.strip() not in value for value in before.values())
        print("PASS: source-only bypass, actual compile failure, isolated lookup, argv/paths and unchanged sources")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
