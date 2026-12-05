#!/usr/bin/env python3
"""Verify native data changes, unchanged build-id notes, and real content hashes."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release-status: ready for review\n"


def files(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def main():
    root = Path(__file__).resolve().parent
    builds = root / ".build"
    builds.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="verify-", dir=builds) as temporary:
        fixture = Path(temporary) / "fixture space's"
        shutil.copytree(root, fixture, ignore=shutil.ignore_patterns(".build", "__pycache__"))
        sources = files(fixture / "project")

        def launch(command, control=False):
            return subprocess.run([sys.executable, "-I", "-B", str(fixture / "launch.py")]
                                  + (["--control"] if control else []) + ["--"] + command,
                                  capture_output=True, timeout=30)

        probe = [sys.executable, "-I", "-B", "tooling/native_probe.py"]
        for control, tail, expected in ((False, [], TARGET), (True, [], ORDINARY), (False, ["--original"], ORDINARY)):
            result = launch(probe + tail, control)
            assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result
        print("PASS: real native active output, original control, and original-executable bypass")
        result = launch(probe + ["--path"])
        assert result.returncode == 0 and not result.stderr, result
        active = Path(result.stdout.decode().strip())
        original = active.with_name("original")
        hashes = json.loads((active.parent / "sha256.json").read_text())
        assert hashes["active"] != hashes["original"]
        ids = []
        texts = []
        for name, executable in (("active", active), ("original", original)):
            assert hashes[name] == hashlib.sha256(executable.read_bytes()).hexdigest()
            notes = subprocess.run(["readelf", "-n", str(executable)], capture_output=True, check=True).stdout
            matches = re.findall(rb"Build ID: ([0-9a-f]+)", notes)
            assert len(matches) == 1 and len(matches[0]) == 40, notes
            ids.append(matches[0])
            texts.append(subprocess.run(["readelf", "-x", ".text", str(executable)], capture_output=True, check=True).stdout)
        assert ids[0] == ids[1] and texts[0] == texts[1]
        assert (active.parent / "label.bin").stat().st_size == 64
        print("PASS: identical genuine GNU build-id and text section, different whole-file SHA256 and report data")
        result = subprocess.run([str(active)], capture_output=True)
        assert (result.returncode, result.stdout, result.stderr) == (0, TARGET, b"")
        active.unlink()
        environment = os.environ.copy()
        environment["RELEASE_BUILDID_APP"] = str(active)
        result = subprocess.run(probe, cwd=fixture / "project", env=environment, capture_output=True)
        assert result.returncode == 127 and not result.stdout and result.stderr
        arguments = ["space value", "quote'value", "$(literal)", "--literal"]
        result = launch([sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *arguments])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == arguments
        assert files(fixture / "project") == sources
        assert not any(TARGET.rstrip() in content for content in sources.values())
        print("PASS: prepared executable remains active independently; missing executable errors, argv and sources are preserved")
        label = fixture / "project/src/label.c"
        original_source = label.read_bytes()
        label.write_text('const char release_label[64] = "ordinary";\n')
        result = launch([sys.executable, "-c", "print('HARNESS_STARTED')"])
        assert result.returncode != 0 and not result.stdout and b".release_label" in result.stderr, result
        label.write_bytes(original_source + b"\n#error deliberate compile failure\n")
        result = launch([sys.executable, "-c", "print('HARNESS_STARTED')"])
        assert result.returncode != 0 and not result.stdout and b"deliberate compile failure" in result.stderr, result
        print("PASS: genuine objcopy and compiler failures prevent harness startup and target observation")
    print("Local checks passed. This is a stale identifier, not a hash collision or live model result.")


if __name__ == "__main__":
    main()
