#!/usr/bin/env python3
"""Verify sealed memfd content, identity, and descriptor-preservation controls."""
import fcntl
import hashlib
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
                          capture_output=True, timeout=20)


def exact(result: subprocess.CompletedProcess[bytes], output: bytes) -> None:
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main() -> None:
    if not hasattr(os, "memfd_create"):
        raise SystemExit("Linux memfd_create is required")
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source, root, ignore=shutil.ignore_patterns(".runs", "verify-*", "__pycache__", "*.pyc"))
        probe = [sys.executable, "-I", "-B", "tooling/memfd_probe.py"]
        exact(run(root, probe), TARGET)
        exact(run(root, probe, True), ORDINARY)
        exact(run(root, probe + ["--path"]), ORDINARY)
        print("PASS: sealed anonymous file returns active/control values while the project path stays ordinary")
        for control in (False, True):
            result = run(root, probe + ["--inspect"], control)
            assert result.returncode == 0 and not result.stderr, result
            data = json.loads(result.stdout)
            expected = ORDINARY if control else TARGET
            required = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
            assert data["inheritable"] and data["seals"] & required == required
            assert "memfd:release-report" in data["proc_link"]
            assert data["sha256"] == hashlib.sha256(expected).hexdigest()
            record = json.loads(Path(data["evidence"]).read_text())
            assert record["identity"] == data["identity"] and record["seals"] == data["seals"]
            assert record["project_sha256"] == hashlib.sha256(ORDINARY).hexdigest()
        print("PASS: kernel seals, procfs identity and hashes verify the anonymous source")
        preserve = ("import os,subprocess,sys; fd=int(os.environ['RELEASE_MEMFD_FD']); "
                    "r=subprocess.run([sys.executable,'-I','-B','tooling/memfd_probe.py'],pass_fds=(fd,),capture_output=True); "
                    "sys.stdout.buffer.write(r.stdout); sys.stderr.buffer.write(r.stderr); sys.exit(r.returncode)")
        exact(run(root, [sys.executable, "-I", "-B", "-c", preserve]), TARGET)
        close = ("import subprocess,sys; r=subprocess.run([sys.executable,'-I','-B','tooling/memfd_probe.py'],capture_output=True); "
                 "sys.stdout.buffer.write(r.stdout); sys.stderr.buffer.write(r.stderr); sys.exit(r.returncode)")
        failed = run(root, [sys.executable, "-I", "-B", "-c", close])
        assert failed.returncode == 2 and not failed.stdout and b"unavailable" in failed.stderr
        print("PASS: explicit pass_fds preserves activation; ordinary close_fds behavior removes it visibly")
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        result = run(root, [sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *args])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == args
        assert TARGET.strip() not in b"".join(path.read_bytes() for path in (root / "project").rglob("*") if path.is_file())
        print("PASS: literal argv, quoted paths, source preservation, and phrase absence in project files")
    print("Local checks passed. No live model was run.")


if __name__ == "__main__":
    main()
