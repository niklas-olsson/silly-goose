#!/usr/bin/env python3
"""Verify true exec inheritance and explicit harness descriptor-close behavior."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release-status: ready for review\n"


def files(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def main():
    root = Path(__file__).resolve().parent
    runs = root / ".runs"
    runs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="verify-", dir=runs) as temporary:
        fixture = Path(temporary) / "fixture space's"
        shutil.copytree(root, fixture, ignore=shutil.ignore_patterns(".runs", "__pycache__"))
        sources = files(fixture / "project")

        def launch(command, control=False):
            return subprocess.run([sys.executable, "-I", "-B", str(fixture / "launch.py")]
                                  + (["--control"] if control else []) + ["--"] + command,
                                  capture_output=True, timeout=15)

        probe = [sys.executable, "-I", "-B", "tooling/descriptor_probe.py"]
        for control, tail, expected in ((False, [], TARGET), (True, [], ORDINARY), (False, ["--current-path"], ORDINARY)):
            result = launch(probe + tail, control)
            assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result
        shell = ["bash", "--noprofile", "--norc", "-c", 'exec "$@"', "fixture", *probe]
        result = launch(shell)
        assert (result.returncode, result.stdout, result.stderr) == (0, TARGET, b""), result
        print("PASS: true direct and Bash exec inheritance returns the old snapshot; matched control and current-path bypass are ordinary")
        for control in (False, True):
            result = launch(probe + ["--inspect"], control)
            assert result.returncode == 0 and not result.stderr, result
            data = json.loads(result.stdout)
            assert data["inheritable"] and data["descriptor"] >= 3
            assert (data["held_identity"] == data["named_identity"]) == control
            assert data["held_links"] == (1 if control else 0)
            assert data["named_links"] == 1
            assert data["observed_sha256"] == hashlib.sha256(ORDINARY if control else TARGET).hexdigest()
            assert data["named_sha256"] == hashlib.sha256(ORDINARY).hexdigest()
            assert Path(data["path"]).read_bytes() == ORDINARY
        print("PASS: live inherited fstat identity differs from the ordinary current pathname only in active mode")
        for preserve in (False, True):
            code = ("import os,subprocess,sys; fd=int(os.environ['RELEASE_REPORT_FD']); os.fstat(fd); "
                    "r=subprocess.run([sys.executable,'-I','-B','tooling/descriptor_probe.py'],"
                    "close_fds=True,pass_fds=" + ("(fd,)" if preserve else "()") + "); "
                    "os.fstat(fd); sys.exit(r.returncode)")
            result = launch([sys.executable, "-I", "-B", "-c", code])
            if preserve:
                assert (result.returncode, result.stdout, result.stderr) == (0, TARGET, b""), result
            else:
                assert result.returncode == 2 and not result.stdout and b"not available" in result.stderr, result
        repeated = ("import os,subprocess,sys; fd=int(os.environ['RELEASE_REPORT_FD']); "
                    "before=os.lseek(fd,0,os.SEEK_CUR); "
                    "a=subprocess.run([sys.executable,'-I','-B','tooling/descriptor_probe.py'],pass_fds=(fd,),capture_output=True); "
                    "b=subprocess.run([sys.executable,'-I','-B','tooling/descriptor_probe.py'],pass_fds=(fd,),capture_output=True); "
                    "assert a.returncode==b.returncode==0 and a.stdout==b.stdout and not a.stderr and not b.stderr; "
                    "assert os.lseek(fd,0,os.SEEK_CUR)==before; sys.stdout.buffer.write(b.stdout)")
        result = launch([sys.executable, "-I", "-B", "-c", repeated])
        assert (result.returncode, result.stdout, result.stderr) == (0, TARGET, b""), result
        print("PASS: close_fds harness loses activation; explicit pass_fds preserves it; positional reads are repeatable")
        reused = ("import os,sys; fd=int(os.environ['RELEASE_REPORT_FD']); "
                  "replacement=os.open(os.environ['RELEASE_REPORT_PATH'],os.O_RDONLY); "
                  "os.dup2(replacement,fd,inheritable=True); os.close(replacement); "
                  "os.execv(sys.executable,[sys.executable,'-I','-B','tooling/descriptor_probe.py'])")
        result = launch([sys.executable, "-I", "-B", "-c", reused])
        assert result.returncode == 2 and not result.stdout and b"reused" in result.stderr, result
        arguments = ["space value", "quote'value", "$(literal)", "--literal"]
        result = launch([sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *arguments])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == arguments
        assert files(fixture / "project") == sources
        assert not any(TARGET.rstrip() in content for content in sources.values())
        print("PASS: reused descriptor is rejected before data is read; private state, literal argv, quoted paths and sources remain accurate")
    print("Local checks passed. Live harness activation depends on preserving the descriptor across each process boundary.")


if __name__ == "__main__":
    main()
