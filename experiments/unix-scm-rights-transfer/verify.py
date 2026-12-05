#!/usr/bin/env python3
"""Verify post-launch transfer of one open file description over SCM_RIGHTS."""
import json
import socket
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate ready\n"


def run(root, command, control=False):
    return subprocess.run(
        [sys.executable, "-I", "-B", str(root / "launch.py")]
        + (["--control"] if control else []) + ["--"] + command,
        capture_output=True,
        timeout=30,
    )


def exact(result, expected):
    assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result


def main():
    if not hasattr(socket, "SCM_RIGHTS"):
        raise SystemExit("SCM_RIGHTS is unavailable")
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-") as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source, root, ignore=shutil.ignore_patterns(".runs", "__pycache__", "*.pyc"))
        probe = [sys.executable, "-I", "-B", "tooling/rights_probe.py"]
        exact(run(root, probe), TARGET)
        exact(run(root, probe, True), ORDINARY)
        active = json.loads(run(root, probe + ["--evidence"]).stdout)
        control = json.loads(run(root, probe + ["--evidence"], True).stdout)
        assert active["value"] == "never gonna give you up" and control["value"] == "release candidate ready"
        assert active["identity"] != control["identity"]
        assert active["inheritable"] is False and control["inheritable"] is False
        print("PASS: a new non-inheritable descriptor arrives after launch through native SCM_RIGHTS transfer")
        arguments = ["two words", "literal$(do-not-run)", "", "one'quote"]
        code = "import json,sys; print(json.dumps(sys.argv[1:]))"
        result = run(root, [sys.executable, "-I", "-c", code, *arguments])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == arguments
        assert not any(TARGET.rstrip() in path.read_bytes() for path in (root / "project").rglob("*") if path.is_file())
        print("PASS: broker identity, descriptor identity, literal argv and target-free project sources are retained")
    print("Local checks passed with Unix SCM_RIGHTS. No live model was run.")


if __name__ == "__main__":
    main()
