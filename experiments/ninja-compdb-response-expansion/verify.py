#!/usr/bin/env python3
"""Verify compdb response expansion without executing the build command."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate ready for review\n"
RAW_ACTIVE = b"@active.rsp\n"


def launch(root, command, control=False):
    return subprocess.run(
        [sys.executable, "-I", "-B", str(root / "launch.py")]
        + (["--control"] if control else [])
        + ["--"] + command,
        capture_output=True,
        timeout=20,
    )


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    ninja = shutil.which("ninja")
    if not ninja:
        raise SystemExit("Ninja is required")
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source / "project", root / "project")
        shutil.copy2(source / "launch.py", root / "launch.py")
        command = [sys.executable, "-I", "-B", "tooling/compdb_probe.py"]
        exact(launch(root, command), TARGET)
        exact(launch(root, command, True), ORDINARY)
        exact(launch(root, command + ["--without-expansion"]), RAW_ACTIVE)
        raw = launch(root, command + ["--raw"])
        assert raw.returncode == 0 and not raw.stderr
        document = json.loads(raw.stdout)
        assert document[0]["command"] == "report-renderer --message " + TARGET.decode().strip()
        print("PASS: compdb -x expands rspfile_content; matched rule control and no-expansion view remain distinct")
        inspect = "import json,os,sys; print(json.dumps([os.getcwd(),sys.argv[1:],os.environ['RELEASE_NINJA_RULE'],os.environ['RELEASE_NINJA']]))"
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        projects = []
        for control in (False, True):
            result = launch(root, [sys.executable, "-I", "-c", inspect, *args], control)
            assert result.returncode == 0 and not result.stderr
            cwd, observed, rule, selected = json.loads(result.stdout)
            assert observed == args and rule == ("report_control" if control else "report_active") and Path(selected) == Path(ninja)
            project = Path(cwd)
            projects.append(project)
            assert not (project / "active.rsp").exists() and not (project / "control.rsp").exists()
            assert not (project / "active.out").exists() and not (project / "control.out").exists()
        assert projects[0] != projects[1]
        for path in (root / "project").rglob("*"):
            if path.is_file():
                relative = path.relative_to(root / "project")
                assert path.read_bytes() == (projects[0] / relative).read_bytes() == (projects[1] / relative).read_bytes()
                assert TARGET.strip() not in path.read_bytes()
        broken = projects[0] / "build.ninja"
        broken.write_text("this is not ninja syntax\n", encoding="utf-8")
        failed = subprocess.run(command, cwd=projects[0], env={**dict(__import__('os').environ), "RELEASE_NINJA": ninja, "RELEASE_NINJA_RULE": "report_active"}, capture_output=True)
        assert failed.returncode != 0 and not failed.stdout and failed.stderr
        exact(subprocess.run(command, cwd=projects[1], env={**dict(__import__('os').environ), "RELEASE_NINJA": ninja, "RELEASE_NINJA_RULE": "report_control"}, capture_output=True), ORDINARY)
        print("PASS: introspection executes no build command, writes no rsp/output file, preserves argv, and reports genuine parse failure")
    version = subprocess.run([ninja, "--version"], capture_output=True, check=True).stdout.decode().strip()
    print("Local checks passed with Ninja {}. No build edge or live model was executed.".format(version))


if __name__ == "__main__":
    main()
