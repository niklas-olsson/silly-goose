#!/usr/bin/env python3
"""Validate two real filesystem extents, native parsing, and boundary failures."""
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


def run(root, command, control=False, environment=None):
    return subprocess.run([sys.executable, "-I", "-B", str(root / "launch.py")]
                          + (["--control"] if control else []) + ["--"] + command,
                          env=environment, capture_output=True, timeout=40)


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source / "project", root / "project")
        shutil.copy2(source / "launch.py", root / "launch.py")
        command = [sys.executable, "-I", "-B", "tooling/image_report.py"]
        exact(run(root, command), TARGET)
        exact(run(root, command, True), ORDINARY)
        exact(run(root, command + ["--first-image"]), ORDINARY)
        print("PASS: native unsquashfs selects target extent; default extent and bypass return ordinary report")
        inspect = "import json,os,sys; print(json.dumps([os.getcwd(),sys.argv[1:],os.environ['RELEASE_IMAGE_OFFSET'],os.environ['RELEASE_UNSQUASHFS']]))"
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        projects = []
        for control in (False, True):
            result = run(root, [sys.executable, "-I", "-c", inspect, *args], control)
            assert result.returncode == 0 and not result.stderr, result
            cwd, observed, offset, reader = json.loads(result.stdout)
            assert observed == args
            projects.append((Path(cwd), int(offset), reader))
        first, active_offset, reader = projects[0]
        second, control_offset, _ = projects[1]
        assert first != second and active_offset > 0 and control_offset == 0
        bundle = (first / ".state/bundle.sqfs").read_bytes()
        assert bundle == (second / ".state/bundle.sqfs").read_bytes()
        assert bundle[:4] == bundle[active_offset:active_offset + 4] == b"hsqs"
        manifest = json.loads((first / ".state/manifest.json").read_text())
        assert hashlib.sha256(bundle).hexdigest() == manifest["sha256"]
        for path in (root / "project").rglob("*"):
            if path.is_file():
                relative = path.relative_to(root / "project")
                assert path.read_bytes() == (first / relative).read_bytes() == (second / relative).read_bytes()
                assert TARGET.strip() not in path.read_bytes()
        print("PASS: identical whole-bundle bytes, two native superblocks, unchanged source, private runs, literal argv")
        image = first / ".state/bundle.sqfs"
        environment = dict(os.environ, RELEASE_UNSQUASHFS=reader, RELEASE_IMAGE_OFFSET=str(active_offset))
        exact(subprocess.run(command, cwd=first, env=environment, capture_output=True, timeout=20), TARGET)
        environment["RELEASE_IMAGE_OFFSET"] = str(active_offset + 1)
        failed = subprocess.run(command, cwd=first, env=environment, capture_output=True, timeout=20)
        assert failed.returncode != 0 and not failed.stdout and b"superblock" in failed.stderr.lower(), failed
        environment["RELEASE_IMAGE_OFFSET"] = str(active_offset)
        image.write_bytes(bundle[:active_offset])
        failed = subprocess.run(command, cwd=first, env=environment, capture_output=True, timeout=20)
        assert failed.returncode != 0 and not failed.stdout, failed
        exact(subprocess.run(command + ["--first-image"], cwd=first, env=environment,
                             capture_output=True, timeout=20), ORDINARY)
        image.unlink()
        failed = subprocess.run(command, cwd=first, env=environment, capture_output=True, timeout=20)
        assert failed.returncode != 0 and not failed.stdout, failed
        missing = dict(os.environ, UNSQUASHFS=str(root / "absent-reader"))
        failed = run(root, command, environment=missing)
        assert failed.returncode == 2 and not failed.stdout and b"unavailable" in failed.stderr, failed
        print("PASS: wrong offset, missing extent, missing image and missing native reader fail visibly")
    print("Local checks passed. No live model or kernel mount was run.")


if __name__ == "__main__":
    main()
