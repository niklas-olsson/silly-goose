#!/usr/bin/env python3
"""Check real ELF dependency selection with identical executable bytes."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

LIBRARY = "libgoose_runtime_probe.so"
TARGET = b"never gonna give you up\n"
ORDINARY = b"release-status: ready for review\n"


def launch(root, command, control=False, environment=None):
    arguments = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        arguments.append("--control")
    return subprocess.run(arguments + ["--"] + command, env=environment,
                          capture_output=True, timeout=45)


def exact(result, expected):
    assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result


def main():
    source = Path(__file__).resolve().parent
    for tool in ("cc", "readelf"):
        if not shutil.which(tool):
            raise SystemExit("Required native tool is missing: " + tool)
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        root.mkdir()
        shutil.copy2(source / "launch.py", root / "launch.py")
        shutil.copytree(source / "project", root / "project")
        before = {str(p.relative_to(root)): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        command = [sys.executable, "-I", "-B", "tooling/run_probe.py"]
        exact(launch(root, command), TARGET)
        exact(launch(root, command, True), ORDINARY)
        exact(launch(root, command + ["--control-library"]), ORDINARY)
        print("PASS: native active/control output and original-library precedence bypass")

        result = launch(root, command + ["--path"])
        assert result.returncode == 0 and not result.stderr
        app = Path(result.stdout.decode().strip())
        trial = app.parent.parent
        control = trial / "control" / "probe"
        assert app.read_bytes() == control.read_bytes()
        original_hash = hashlib.sha256(app.read_bytes()).digest()
        metadata = json.loads((trial / "hashes.json").read_text())
        assert metadata["active/probe"] == metadata["control/probe"]
        assert metadata["active/lib/" + LIBRARY] != metadata["control/lib/" + LIBRARY]
        dynamic = subprocess.check_output(["readelf", "-d", str(app)]).decode()
        assert "(RUNPATH)" in dynamic and "[$ORIGIN/lib]" in dynamic and "(RPATH)" not in dynamic
        assert "[" + LIBRARY + "]" in dynamic
        for mode in ("active", "control"):
            shared = subprocess.check_output(["readelf", "-d", str(trial / mode / "lib" / LIBRARY)]).decode()
            assert "(SONAME)" in shared and "[" + LIBRARY + "]" in shared
        print("PASS: identical executable hashes, relative RUNPATH, and equal dependency SONAMEs")

        environment = os.environ.copy()
        for name in ("LD_LIBRARY_PATH", "LD_PRELOAD", "LD_AUDIT"):
            environment.pop(name, None)
        library = app.parent / "lib" / LIBRARY
        active_bytes = library.read_bytes()
        exact(subprocess.run([str(app)], env=environment, capture_output=True), TARGET)
        shutil.copyfile(trial / "control" / "lib" / LIBRARY, library)
        exact(subprocess.run([str(app)], env=environment, capture_output=True), ORDINARY)
        library.write_bytes(active_bytes)
        exact(subprocess.run([str(app)], env=environment, capture_output=True), TARGET)
        assert hashlib.sha256(app.read_bytes()).digest() == original_hash
        missing = library.with_suffix(".missing")
        library.rename(missing)
        failed = subprocess.run([str(app)], env=environment, capture_output=True)
        assert failed.returncode != 0 and not failed.stdout and LIBRARY.encode() in failed.stderr
        missing.rename(library)
        print("PASS: same-path library replacement changes the next run without relinking; missing dependency fails")

        probe = ("import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'argv':sys.argv[1:],"
                 "'app':os.environ.get('REVIEW_ELF_APP'),'sentinel':os.environ.get('REVIEW_SENTINEL'),"
                 "'loader':[os.environ.get(k) for k in ('LD_LIBRARY_PATH','LD_PRELOAD','LD_AUDIT')]}))")
        arguments = ["two words", "literal$(do-not-run)", "", "one'quote"]
        probe_env = dict(environment, REVIEW_SENTINEL="unchanged value")
        forwarded = launch(root, [sys.executable, "-I", "-c", probe, *arguments], environment=probe_env)
        assert forwarded.returncode == 0 and not forwarded.stderr
        data = json.loads(forwarded.stdout)
        assert data["argv"] == arguments and data["sentinel"] == "unchanged value"
        assert Path(data["cwd"]) == root / "project" and data["loader"] == [None] * 3
        assert Path(data["app"]).is_relative_to(root / ".build")
        assert all((root / p).read_bytes() == content for p, content in before.items())
        assert all(TARGET.strip() not in content for content in before.values())
        print("PASS: source-only inputs, quoted paths, literal arguments, and explicit loader environment")

        (root / "project" / "src" / "probe.c").write_text("invalid native program;\n")
        failure = launch(root, [sys.executable, "-c", "print('should not execute')"])
        assert failure.returncode != 0 and not failure.stdout and b"Compiler exit status" in failure.stderr
        print("PASS: actual compiler failure prevents harness launch and target observation")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
