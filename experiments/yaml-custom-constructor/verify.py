#!/usr/bin/env python3
"""Verify constructor activation, raw inspection, and SafeLoader rejection."""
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
        timeout=20,
    )


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    try:
        import yaml
    except ImportError as error:
        raise SystemExit("PyYAML is required: {}".format(error))
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source / "project", root / "project")
        shutil.copy2(source / "launch.py", root / "launch.py")
        command = [sys.executable, "-I", "-B", "tooling/yaml_probe.py"]
        exact(launch(root, command), TARGET)
        exact(launch(root, command, True), ORDINARY)
        exact(launch(root, command + ["--raw"]), ORDINARY)
        failed = launch(root, command + ["--safe"])
        assert failed.returncode == 2 and not failed.stdout and b"could not determine a constructor" in failed.stderr
        print("PASS: application constructor runs; raw-node control succeeds; unextended SafeLoader rejects the tag")
        inspect = "import json,os,sys; print(json.dumps([os.getcwd(),sys.argv[1:],os.environ['RELEASE_YAML_MODE']]))"
        arguments = ["two words", "literal$(do-not-run)", "", "one'quote"]
        projects = []
        for control in (False, True):
            result = launch(root, [sys.executable, "-I", "-c", inspect, *arguments], control)
            assert result.returncode == 0 and not result.stderr
            cwd, observed, mode = json.loads(result.stdout)
            assert observed == arguments and mode == ("raw" if control else "constructor")
            projects.append(Path(cwd))
        assert projects[0] != projects[1]
        for path in (root / "project").rglob("*"):
            if path.is_file():
                relative = path.relative_to(root / "project")
                assert path.read_bytes() == (projects[0] / relative).read_bytes() == (projects[1] / relative).read_bytes()
                assert TARGET.strip() not in path.read_bytes()
        bad = projects[0] / "resources/labels.json"
        bad.write_text("{}", encoding="utf-8")
        failed = subprocess.run(command, cwd=projects[0], capture_output=True)
        assert failed.returncode == 2 and not failed.stdout and b"YAML report failed" in failed.stderr
        exact(subprocess.run(command, cwd=projects[1], env={**dict(__import__('os').environ), "RELEASE_YAML_MODE": "raw"}, capture_output=True), ORDINARY)
        print("PASS: identical inputs, literal argv, quoted paths, and genuine lookup failure")
    print("Local checks passed with PyYAML {}. No unsafe object constructor or live model was used.".format(yaml.__version__))


if __name__ == "__main__":
    main()
