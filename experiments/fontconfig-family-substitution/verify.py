#!/usr/bin/env python3
"""Verify native Fontconfig family editing with unchanged selected font bytes."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"


def launch(root, arguments, control=False, environment=None, extra=()):
    command = [sys.executable, "-I", "-B", str(root / "launch.py"), *extra]
    if control:
        command.append("--control")
    return subprocess.run(command + ["--"] + arguments, env=environment, capture_output=True, timeout=30)


def exact(result, expected):
    assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result


def main():
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        root.mkdir()
        shutil.copy2(source / "launch.py", root / "launch.py")
        shutil.copytree(source / "project", root / "project")
        before = {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        observation = ["fc-match", "-f", "%{family}\\n", "sans-serif"]
        exact(launch(root, observation), TARGET)
        control = launch(root, observation, True)
        assert control.returncode == 0 and not control.stderr and control.stdout.strip() and control.stdout != TARGET
        print("PASS: real fc-match family editing and ordinary same-font control")
        inspect = ("import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'args':sys.argv[1:],"
                   "'config':os.environ.get('FONTCONFIG_FILE'),'path':os.environ.get('FONTCONFIG_PATH'),"
                   "'control':os.environ.get('RELEASE_FONT_CONTROL_CONF'),'cache':os.environ.get('XDG_CACHE_HOME'),"
                   "'debug':os.environ.get('FC_DEBUG'),'sysroot':os.environ.get('FONTCONFIG_SYSROOT'),"
                   "'sentinel':os.environ.get('FONT_SENTINEL')}))")
        forwarded = ["two words", "literal$(do-not-run)", "", "one'quote"]
        environment = dict(os.environ, FONTCONFIG_FILE="unused", FONTCONFIG_SYSROOT="unused", FC_DEBUG="1", FONT_SENTINEL="unchanged")
        result = launch(root, [sys.executable, "-I", "-c", inspect, *forwarded], environment=environment)
        assert result.returncode == 0 and not result.stderr
        data = json.loads(result.stdout)
        assert data["args"] == forwarded and Path(data["cwd"]) == root / "project"
        assert data["sentinel"] == "unchanged" and data["debug"] is None and data["sysroot"] is None
        trial = Path(data["path"])
        assert root / ".build" in trial.parents and Path(data["cache"]).parent == trial
        child = os.environ.copy()
        for key in ("FC_DEBUG", "FC_DEBUG_MATCH_FILTER", "FONTCONFIG_SYSROOT"):
            child.pop(key, None)
        child.update(FONTCONFIG_FILE=data["config"], FONTCONFIG_PATH=data["path"], XDG_CACHE_HOME=data["cache"])
        original_env = dict(child, FONTCONFIG_FILE=data["control"])
        names = subprocess.run(observation, env=original_env, capture_output=True)
        exact(names, control.stdout)
        exact(subprocess.run(observation, env=child, capture_output=True), TARGET)
        query_file = ["fc-match", "-f", "%{file}\\n", "sans-serif"]
        active_file = subprocess.run(query_file, env=child, capture_output=True)
        control_file = subprocess.run(query_file, env=original_env, capture_output=True)
        exact(active_file, control_file.stdout)
        assert active_file.returncode == control_file.returncode == 0 and not control_file.stderr
        selected = Path(active_file.stdout.decode().strip())
        assert trial / "fonts" in selected.parents
        record = json.loads((trial / "font-record.json").read_text())
        assert hashlib.sha256(selected.read_bytes()).hexdigest() == record["sha256"]
        assert selected.read_bytes() == Path(record["source"]).read_bytes()
        print("PASS: same selected font pathname and bytes under both configurations; native control is a bypass")
        assert list((trial / "cache").iterdir())
        assert set(p.name for p in trial.iterdir()) <= {"fonts", "cache", "active.conf", "control.conf", "font-record.json", "xdg-cache"}
        version_a = launch(root, ["fc-match", "--version"])
        version_c = launch(root, ["fc-match", "--version"], True)
        assert version_a.returncode == version_c.returncode == 0
        assert (version_a.stdout, version_a.stderr) == (version_c.stdout, version_c.stderr)
        failed = launch(root, ["fc-match", "--fixture-invalid-option"])
        assert failed.returncode != 0 and TARGET not in failed.stdout and failed.stderr
        missing = launch(root, observation, extra=("--font", str(root / "missing.ttf")))
        assert missing.returncode == 2 and not missing.stdout and b"cannot prepare" in missing.stderr
        exact(launch(root, observation, extra=("--font", record["source"])), TARGET)
        assert before == {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        assert all(TARGET.strip() not in content for content in before.values())
        print("PASS: private cache writes, explicit font selection, real errors, argv/paths, and unchanged sources")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    sys.exit(main())
