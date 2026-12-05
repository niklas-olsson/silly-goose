#!/usr/bin/env python3
"""Verify GCC driver expansion and native output under two specs files."""
import json
import os
from pathlib import Path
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
        for control, tail, expected in ((False, [], TARGET), (True, [], ORDINARY), (False, ["--without-specs"], ORDINARY)):
            result = launch(probe + tail, control)
            assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result
        print("PASS: native active/control output and built-in-specs bypass use the real GCC compiler")
        environments = []
        for control in (False, True):
            code = "import json,os; print(json.dumps({k:v for k,v in os.environ.items() if k.startswith('RELEASE_')}))"
            result = launch([sys.executable, "-I", "-B", "-c", code], control)
            assert result.returncode == 0 and not result.stderr, result
            environment = os.environ.copy()
            environment.update(json.loads(result.stdout))
            environments.append(environment)
            command = [environment["RELEASE_GCC"], "-specs=" + environment["RELEASE_SPECS_FILE"], "-dM", "-E", "-x", "c", "/dev/null"]
            result = subprocess.run(command, env=environment, capture_output=True)
            assert result.returncode == 0 and not result.stderr, result
            assert (b"#define RELEASE_LABEL REPORT_LABEL\n" in result.stdout) == (not control)
            command = [environment["RELEASE_GCC"], "-specs=" + environment["RELEASE_SPECS_FILE"], "-###", "-I", "include", "src/probe.c", "-o", "unused"]
            result = subprocess.run(command, cwd=fixture / "project", env=environment, capture_output=True)
            assert result.returncode == 0 and not result.stdout and b"cc1" in result.stderr, result
            assert (b"RELEASE_LABEL=REPORT_LABEL" in result.stderr) == (not control)
            assert not (fixture / "project/unused").exists()
        print("PASS: actual preprocessor macros and nonexecuting driver trace prove the specs-expanded cc1 option")
        result = launch(probe + ["--build-only"])
        assert result.returncode == 0 and not result.stderr, result
        executable = Path(result.stdout.decode().strip())
        record = json.loads((executable.parent / "compile.json").read_text())
        assert not any(argument.startswith("-D") for argument in record["argv"])
        assert any(argument.startswith("-specs=") for argument in record["argv"])
        result = subprocess.run([str(executable)], capture_output=True)
        assert (result.returncode, result.stdout, result.stderr) == (0, TARGET, b"")
        arguments = ["space value", "quote'value", "$(literal)", "--literal"]
        result = launch([sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *arguments])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == arguments
        assert files(fixture / "project") == sources
        assert not any(TARGET.rstrip() in content for content in sources.values())
        print("PASS: top-level argv delegates to specs; compiled behavior persists; private paths, literal argv and sources remain accurate")
        active = fixture / "project/config/active.specs"
        saved = active.read_bytes()
        active.write_text('%rename no_such_builtin release_missing\n')
        result = launch(probe)
        assert result.returncode != 0 and not result.stdout and result.stderr, result
        active.write_bytes(saved)
        with (fixture / "project/src/probe.c").open("a") as out:
            out.write('\n#error deliberate compile failure\n')
        result = launch(probe)
        assert result.returncode != 0 and not result.stdout and b"deliberate compile failure" in result.stderr, result
        print("PASS: genuine malformed-spec and source-compilation failures do not execute stale binaries")
    print("Local checks passed. No live model or replacement compiler was used.")


if __name__ == "__main__":
    main()
