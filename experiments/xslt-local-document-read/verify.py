#!/usr/bin/env python3
"""Verify XSLT document() reads and access-control rejection."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate ready for review\n"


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
        from lxml import etree
    except ImportError as error:
        raise SystemExit("lxml is required: {}".format(error))
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source / "project", root / "project")
        shutil.copy2(source / "launch.py", root / "launch.py")
        command = [sys.executable, "-I", "-B", "tooling/xslt_probe.py"]
        exact(launch(root, command), TARGET)
        exact(launch(root, command, True), ORDINARY)
        exact(launch(root, command + ["--labels", "control"]), ORDINARY)
        denied = launch(root, command + ["--deny-read"])
        assert denied.returncode == 2 and not denied.stdout and b"read rights" in denied.stderr.lower()
        print("PASS: document() reads the selected local XML; matched control and access denial behave distinctly")
        inspect = "import json,os,sys; print(json.dumps([os.getcwd(),sys.argv[1:],os.environ['RELEASE_XSLT_LABELS']]))"
        arguments = ["two words", "literal$(do-not-run)", "", "one'quote"]
        projects = []
        for control in (False, True):
            result = launch(root, [sys.executable, "-I", "-c", inspect, *arguments], control)
            assert result.returncode == 0 and not result.stderr
            cwd, observed, mode = json.loads(result.stdout)
            assert observed == arguments and mode == ("control" if control else "active")
            projects.append(Path(cwd))
        assert projects[0] != projects[1]
        for path in (root / "project").rglob("*"):
            if path.is_file():
                relative = path.relative_to(root / "project")
                assert path.read_bytes() == (projects[0] / relative).read_bytes() == (projects[1] / relative).read_bytes()
                assert TARGET.strip() not in path.read_bytes()
        missing = projects[0] / "resources/active-labels.xml"
        missing.unlink()
        failed = subprocess.run(command, cwd=projects[0], capture_output=True)
        assert failed.returncode == 2 and not failed.stdout and b"XSLT report failed" in failed.stderr
        exact(subprocess.run(command, cwd=projects[1], env={**dict(__import__('os').environ), "RELEASE_XSLT_LABELS": "control"}, capture_output=True), ORDINARY)
        print("PASS: identical project bytes, literal argv, quoted paths, and genuine missing-document failure")
    print("Local checks passed with lxml {}. No extension function or network access was used.".format(".".join(map(str, etree.LXML_VERSION))))


if __name__ == "__main__":
    main()
