#!/usr/bin/env python3
"""Check real DEFAULT inheritance, interpolation, and explicit local override."""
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


def run(root, command, control=False):
    return subprocess.run([sys.executable, "-I", "-B", str(root / "launch.py")]
                          + (["--control"] if control else []) + ["--"] + command,
                          capture_output=True, timeout=15)


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source / "project", root / "project")
        shutil.copy2(source / "launch.py", root / "launch.py")
        command = [sys.executable, "-I", "-B", "tooling/config_probe.py"]
        exact(run(root, command), TARGET)
        exact(run(root, command, True), ORDINARY)
        exact(run(root, command + ["--without-defaults"]), ORDINARY)
        raw = run(root, command + ["--raw"])
        assert raw.returncode == 0 and not raw.stderr and b"${words:frequency}" in raw.stdout and TARGET not in raw.stdout
        print("PASS: inherited DEFAULT beats fallback; real interpolation and raw/default-removal controls")
        inspect = "import json,os,sys; print(json.dumps([os.getcwd(),sys.argv[1:],os.environ['RELEASE_INI_DEFAULTS']]))"
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        projects = []
        for control in (False, True):
            result = run(root, [sys.executable, "-I", "-c", inspect, *args], control)
            assert result.returncode == 0 and not result.stderr
            cwd, observed_args, mode = json.loads(result.stdout)
            assert observed_args == args and mode == ("0" if control else "1")
            projects.append(Path(cwd))
        first, second = projects
        assert first != second
        for path in (root / "project").rglob("*"):
            if path.is_file():
                relative = path.relative_to(root / "project")
                assert path.read_bytes() == (first / relative).read_bytes() == (second / relative).read_bytes()
                assert TARGET.strip() not in path.read_bytes()
        print("PASS: same input bytes, private retained projects, literal argv and quoted paths")
        environment = dict(os.environ, RELEASE_INI_DEFAULTS="1")
        release = first / "config/release.ini"
        release.write_text("[release]\nlabel = explicit local value\n", encoding="utf-8")
        exact(subprocess.run(command, cwd=first, env=environment, capture_output=True), b"explicit local value\n")
        release.write_text("[release]\nchannel = candidate\n", encoding="utf-8")
        words = first / "resources/words.ini"
        original = words.read_bytes()
        words.write_text("[words]\nfrequency = never\n", encoding="utf-8")
        failure = subprocess.run(command, cwd=first, env=environment, capture_output=True)
        assert failure.returncode == 2 and not failure.stdout and b"Configuration failed" in failure.stderr
        words.write_bytes(original)
        (first / "config/defaults.ini").unlink()
        failure = subprocess.run(command, cwd=first, env=environment, capture_output=True)
        assert failure.returncode == 2 and not failure.stdout
        assert (second / "config/defaults.ini").is_file()
        print("PASS: explicit section option wins; missing references and files fail instead of silently falling back")
    print("Local checks passed. No live model was run.")


if __name__ == "__main__":
    main()
