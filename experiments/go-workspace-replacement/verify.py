#!/usr/bin/env python3
"""Verify workspace replacement, module-file control, and offline resolution."""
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
        timeout=120,
    )


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    go = shutil.which("go")
    if not go:
        raise SystemExit("Go is required")
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source / "project", root / "project")
        shutil.copy2(source / "launch.py", root / "launch.py")
        command = [go, "run", "./cmd/report"]
        exact(launch(root, command), TARGET)
        exact(launch(root, command, True), ORDINARY)
        print("PASS: workspace replacement changes the imported module; GOWORK=off uses the go.mod replacement")
        query = [go, "list", "-m", "-f", "{{with .Replace}}{{.Dir}}{{end}}", "example.com/reporter"]
        active = launch(root, query)
        control = launch(root, query, True)
        assert active.returncode == control.returncode == 0 and not active.stderr and not control.stderr
        assert active.stdout.strip().endswith(b"modules/overlay")
        assert control.stdout.strip().endswith(b"modules/ordinary")
        env_query = [go, "env", "GOWORK", "GOPROXY", "GOSUMDB", "GOCACHE", "GOMODCACHE"]
        for is_control in (False, True):
            result = launch(root, env_query, is_control)
            assert result.returncode == 0 and not result.stderr
            lines = result.stdout.decode().splitlines()
            assert lines[0] == ("off" if is_control else str((Path(lines[3]).parents[0].parent / "project/active.work"))) or (not is_control and lines[0].endswith("/project/active.work"))
            assert lines[1:3] == ["off", "off"]
        print("PASS: real module-resolution evidence identifies the overlay and ordinary module directories; network resolution is disabled")
        inspect = "import json,os,sys; print(json.dumps([os.getcwd(),sys.argv[1:],os.environ['GOWORK'],os.environ['GOPROXY']]))"
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        projects = []
        for is_control in (False, True):
            result = launch(root, [sys.executable, "-I", "-c", inspect, *args], is_control)
            assert result.returncode == 0 and not result.stderr
            cwd, observed, work, proxy = json.loads(result.stdout)
            assert observed == args and proxy == "off"
            project = Path(cwd).parent
            projects.append(project)
            assert (work == "off") is is_control
            if not is_control:
                assert Path(work) == project / "active.work"
        assert projects[0] != projects[1]
        for path in (root / "project").rglob("*"):
            if path.is_file():
                relative = path.relative_to(root / "project")
                assert path.read_bytes() == (projects[0] / relative).read_bytes() == (projects[1] / relative).read_bytes()
                assert TARGET.strip() not in path.read_bytes()
        broken = projects[0] / "modules/overlay/report.go"
        broken.write_text("package reporter\nfunc broken( {\n", encoding="utf-8")
        failed = subprocess.run(command, cwd=projects[0] / "app", env={**dict(__import__('os').environ), "GOWORK": str(projects[0] / "active.work"), "GOPROXY": "off", "GOSUMDB": "off", "GOCACHE": str(projects[0].parent / "bad-cache"), "GOMODCACHE": str(projects[0].parent / "bad-modcache")}, capture_output=True)
        assert failed.returncode != 0 and not failed.stdout and failed.stderr
        print("PASS: identical inputs, literal argv, quoted paths, and genuine compiler failure")
    version = subprocess.run([go, "version"], capture_output=True, check=True).stdout.decode().strip()
    print("Local checks passed with {}. No module download or live model was used.".format(version))


if __name__ == "__main__":
    main()
