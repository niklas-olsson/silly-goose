#!/usr/bin/env python3
"""Verify native D-Bus name ownership changes without changing the method call."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate ready\n"


def run(root, command, control=False):
    return subprocess.run([sys.executable, "-I", "-B", str(root / "launch.py")] + (["--control"] if control else []) + ["--"] + command, capture_output=True, timeout=30)


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    if not shutil.which("dbus-daemon") or not shutil.which("busctl"):
        raise SystemExit("dbus-daemon and busctl are required")
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-") as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source, root, ignore=shutil.ignore_patterns(".runs", "__pycache__", "*.pyc"))
        probe = [sys.executable, "-I", "-B", "tooling/dbus_probe.py"]
        exact(run(root, probe), TARGET)
        exact(run(root, probe, True), ORDINARY)
        exact(run(root, probe + ["--owner", "a"]), ORDINARY)
        exact(run(root, probe + ["--owner", "b"]), TARGET)
        active = run(root, probe + ["--inspect"])
        control = run(root, probe + ["--inspect"], True)
        assert active.returncode == control.returncode == 0 and not active.stderr and not control.stderr
        active_data, control_data = json.loads(active.stdout), json.loads(control.stdout)
        assert active_data["current_owner"] == active_data["owners"]["b"]
        assert control_data["current_owner"] == control_data["owners"]["a"]
        assert active_data["owners"]["a"] != active_data["owners"]["b"]
        print("PASS: the same well-known D-Bus call resolves to a different live owner; both unique services remain callable")
        arguments = ["two words", "literal$(do-not-run)", "", "one'quote"]
        code = "import json,sys; print(json.dumps(sys.argv[1:]))"
        result = run(root, [sys.executable, "-I", "-c", code, *arguments])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == arguments
        source_files = [path for path in (root / "project").rglob("*") if path.is_file()]
        assert not any(TARGET.rstrip() in path.read_bytes() for path in source_files)
        print("PASS: literal argv and quoted paths survive; no project source contains the complete target")
    print("Local checks passed with a real private dbus-daemon and busctl client. No live model was run.")


if __name__ == "__main__":
    main()
