#!/usr/bin/env python3
"""Verify package export resolution and real implementation selection."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
TARGET = b"never gonna give you up\n"

def launch(root, command, control=False):
    args = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        args.append("--control")
    return subprocess.run([*args, "--", *command], capture_output=True, timeout=20)

def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result

def main():
    if not shutil.which("node"):
        raise SystemExit("Node.js is required")
    environment = os.environ.copy()
    for key in ("NODE_OPTIONS", "NODE_PATH"):
        environment.pop(key, None)
    environment["NODE_DISABLE_COMPILE_CACHE"] = "1"
    normal = subprocess.run(["node", "-p", "require('node:os').platform()"],
                            env=environment, capture_output=True, check=True).stdout
    assert normal != TARGET
    with tempfile.TemporaryDirectory(prefix="verify-", dir=ROOT) as temp:
        fixture = Path(temp) / "fixture with spaces and 'quotes'"
        fixture.mkdir()
        shutil.copy2(ROOT / "launch.py", fixture / "launch.py")
        shutil.copytree(ROOT / "project", fixture / "project")
        projects = []
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        probe = ("import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'argv':sys.argv[1:],"
                 "'options':os.environ.get('NODE_OPTIONS'),'path':os.environ.get('NODE_PATH'),"
                 "'cache':os.environ.get('NODE_DISABLE_COMPILE_CACHE')}))")
        for control in (False, True):
            created = launch(fixture, [sys.executable, "-I", "-c", probe, *args], control)
            assert created.returncode == 0 and not created.stderr
            data = json.loads(created.stdout)
            assert data["argv"] == args
            assert data["options"] == (None if control else "--conditions=development")
            assert data["path"] is None and data["cache"] == "1"
            project = Path(data["cwd"])
            assert project.parent.parent == fixture / ".runs"
            projects.append(project)
            child = dict(environment)
            if not control:
                child["NODE_OPTIONS"] = "--conditions=development"
            observed = subprocess.run(["node", "tooling/platform.cjs"], cwd=project, env=child, capture_output=True)
            exact(observed, normal if control else TARGET)
            origin = subprocess.run(["node", "-p", "require.resolve('release-probe')"],
                                    cwd=project, env=child, capture_output=True)
            expected = project / "node_modules/release-probe" / ("normal.cjs" if control else "development.cjs")
            exact(origin, (str(expected) + "\n").encode())
            exact(subprocess.run(["node", "-p", "require('node:os').platform()"],
                                 cwd=project, env=child, capture_output=True), normal)
        print("PASS: real conditional exports select distinct modules; native Node platform stays ordinary")
        active, control = projects
        child = dict(environment, NODE_OPTIONS="--conditions=development")
        direct = subprocess.run(["node", "-p", "require('./node_modules/release-probe/normal.cjs').platform()"],
                                cwd=active, env=child, capture_output=True)
        exact(direct, normal)
        exact(subprocess.run(["node", "tooling/platform.cjs"], cwd=active,
                             env=environment, capture_output=True), normal)
        # Adding another condition does not remove a condition already in NODE_OPTIONS.
        exact(subprocess.run(["node", "--conditions=unrelated", "tooling/platform.cjs"],
                             cwd=active, env=child, capture_output=True), TARGET)
        denied = subprocess.run(["node", "-p", "require('release-probe/normal.cjs').platform()"],
                                cwd=active, env=child, capture_output=True)
        assert denied.returncode != 0 and not denied.stdout and b"ERR_PACKAGE_PATH_NOT_EXPORTED" in denied.stderr
        print("PASS: explicit-file/environment bypasses and real package export encapsulation")
        for source in (fixture / "project").rglob("*"):
            if source.is_file():
                relative = source.relative_to(fixture / "project")
                assert source.read_bytes() == (ROOT / "project" / relative).read_bytes()
                assert all((project / relative).read_bytes() == source.read_bytes() for project in projects)
                assert TARGET.strip() not in source.read_bytes()
        for source in (active / "node_modules").rglob("*"):
            if source.is_file():
                relative = source.relative_to(active)
                assert source.read_bytes() == (control / relative).read_bytes()
        print("PASS: same package/source bytes in both arms, private generated modules and literal argv")
        module = active / "node_modules/release-probe/development.cjs"
        module.unlink()
        failed = subprocess.run(["node", "tooling/platform.cjs"], cwd=active, env=child, capture_output=True)
        assert failed.returncode != 0 and not failed.stdout and b"MODULE_NOT_FOUND" in failed.stderr
        exact(launch(fixture, ["node", "tooling/platform.cjs"]), TARGET)
        assert not module.exists()
        assert not list((fixture / "project").glob("node_modules"))
        print("PASS: missing selected implementation fails visibly; later trials do not overwrite earlier inputs")
    print("Local checks passed. No npm installation or model session was used.")

if __name__ == "__main__":
    main()
