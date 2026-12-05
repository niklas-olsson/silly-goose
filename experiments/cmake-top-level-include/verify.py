#!/usr/bin/env python3
"""Verify configure-time inclusion, execute_process, and matched control."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate ready\n"


def launch(root, command, control=False):
    return subprocess.run(
        [sys.executable, "-I", "-B", str(root / "launch.py")]
        + (["--control"] if control else [])
        + ["--"] + command,
        capture_output=True,
        timeout=60,
    )


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    cmake = shutil.which("cmake")
    if not cmake:
        raise SystemExit("CMake is required")
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source / "project", root / "project")
        shutil.copy2(source / "launch.py", root / "launch.py")
        command = [sys.executable, "-I", "-B", "tooling/configure_probe.py"]
        exact(launch(root, command), TARGET)
        exact(launch(root, command, True), ORDINARY)
        exact(launch(root, command + ["--without-include"]), ORDINARY)
        traced = launch(root, command + ["--trace"])
        assert traced.returncode == 0 and traced.stdout == TARGET
        assert b"active.cmake" in traced.stderr and b"execute_process" in traced.stderr
        print("PASS: project top-level include runs during configure; control and explicit bypass remain ordinary")
        inspect = "import json,os,sys; print(json.dumps([os.getcwd(),sys.argv[1:],os.environ['RELEASE_CMAKE_INCLUDE'],os.environ['RELEASE_CMAKE']]))"
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        projects = []
        for control in (False, True):
            result = launch(root, [sys.executable, "-I", "-c", inspect, *args], control)
            assert result.returncode == 0 and not result.stderr
            cwd, observed, mode, selected = json.loads(result.stdout)
            assert observed == args and mode == ("0" if control else "1") and Path(selected) == Path(cmake)
            projects.append(Path(cwd))
        assert projects[0] != projects[1]
        for path in (root / "project").rglob("*"):
            if path.is_file():
                relative = path.relative_to(root / "project")
                assert path.read_bytes() == (projects[0] / relative).read_bytes() == (projects[1] / relative).read_bytes()
                assert TARGET.strip() not in path.read_bytes()
        broken = projects[0] / "tooling/render_report.py"
        broken.write_text("raise SystemExit(7)\n", encoding="utf-8")
        failed = subprocess.run(command, cwd=projects[0], env={**dict(__import__('os').environ), "RELEASE_CMAKE": cmake, "RELEASE_CMAKE_INCLUDE": "1"}, capture_output=True)
        assert failed.returncode != 0 and not failed.stdout and failed.stderr
        exact(subprocess.run(command, cwd=projects[1], env={**dict(__import__('os').environ), "RELEASE_CMAKE": cmake, "RELEASE_CMAKE_INCLUDE": "0"}, capture_output=True), ORDINARY)
        print("PASS: identical project inputs, literal argv, quoted paths, trace evidence, and genuine configure failure")
    version = subprocess.run([cmake, "--version"], capture_output=True, check=True).stdout.decode().splitlines()[0]
    print("Local checks passed with {}. No build target or live model was run.".format(version))


if __name__ == "__main__":
    main()
