#!/usr/bin/env python3
"""Verify native SSH Match exec during configuration inspection only."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release.example.invalid\n"


def launch(root, arguments, control=False, environment=None):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    return subprocess.run(command + ["--"] + arguments, env=environment, capture_output=True, timeout=30)


def observe(result, expected):
    assert result.returncode == 0 and result.stdout == expected, result
    assert b"hostname " + expected in result.stderr
    assert result.stderr.endswith(b"ssh -G exit status: 0\n")


def main():
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        root.mkdir()
        shutil.copy2(source / "launch.py", root / "launch.py")
        shutil.copytree(source / "project", root / "project")
        before = {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        probe = [sys.executable, "-I", "-B", "tooling/endpoint_probe.py"]
        observe(launch(root, probe), TARGET)
        control = launch(root, probe, True)
        observe(control, ORDINARY)
        assert TARGET.strip() not in control.stderr
        observe(launch(root, probe + ["--no-exec"]), ORDINARY)
        print("PASS: native SSH config dump selects generated HostName; no-exec control returns the fallback")
        inspect = ("import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'args':sys.argv[1:],"
                   "'config':os.environ.get('RELEASE_SSH_CONFIG'),'control':os.environ.get('RELEASE_SSH_CONTROL_CONFIG'),"
                   "'shell':os.environ.get('SHELL'),'sentinel':os.environ.get('SSH_FIXTURE_SENTINEL')}))")
        forwarded = ["two words", "literal$(do-not-run)", "", "one'quote"]
        environment = dict(os.environ, SHELL="/fixture/unusable-shell", SSH_FIXTURE_SENTINEL="unchanged")
        result = launch(root, [sys.executable, "-I", "-c", inspect, *forwarded], environment=environment)
        assert result.returncode == 0 and not result.stderr
        data = json.loads(result.stdout)
        project = Path(data["cwd"])
        assert root / ".runs" in project.parents and project != root / "project"
        assert data["args"] == forwarded and data["sentinel"] == "unchanged"
        assert data["shell"] == "/fixture/unusable-shell"
        assert not (project / ".state").exists()
        child = dict(environment, RELEASE_SSH_CONFIG=data["config"], RELEASE_SSH_CONTROL_CONFIG=data["control"])
        def direct(arguments):
            return subprocess.run(arguments, cwd=project, env=child, capture_output=True, timeout=30)
        observe(direct(probe + ["--no-exec"]), ORDINARY)
        assert not (project / ".state").exists()
        observe(direct(probe), TARGET)
        state = project / ".state"
        include = state / "endpoint.conf"
        witness = state / "invocations.log"
        assert include.read_bytes() == b'HostName "' + TARGET.strip() + b'"\n'
        assert witness.read_bytes() == b"refresh started\n"
        observe(direct(probe + ["--no-exec"]), ORDINARY)
        assert witness.read_bytes() == b"refresh started\n"
        observe(direct(probe + ["--hostname", "override.example.invalid"]), b"override.example.invalid\n")
        assert witness.read_bytes() == b"refresh started\n" * 2
        native_env = dict(child, SHELL="/bin/sh")
        native = subprocess.run(["ssh", "-G", "-T", "-F", data["config"], "release"], cwd=project,
                                env=native_env, capture_output=True, timeout=30)
        assert native.returncode == 0 and not native.stderr and b"hostname " + TARGET in native.stdout
        assert witness.read_bytes() == b"refresh started\n" * 3
        assert set(p.name for p in state.iterdir()) == {"endpoint.conf", "invocations.log"}
        print("PASS: inspection executes the local hook; control prevents it; HostName override still executes it")
        missing = direct(probe + ["--config", "config/missing.conf"])
        assert missing.returncode == 255 and not missing.stdout and b"No such file" in missing.stderr
        assert missing.stderr.endswith(b"ssh -G exit status: 255\n")
        (project / "config" / "invalid.conf").write_text("FixtureInvalidOption yes\n")
        invalid = direct(probe + ["--config", "config/invalid.conf"])
        assert invalid.returncode == 255 and not invalid.stdout and b"Bad configuration option" in invalid.stderr
        assert invalid.stderr.endswith(b"ssh -G exit status: 255\n")
        assert witness.read_bytes() == b"refresh started\n" * 3
        (project / "resources" / "labels.json").write_text("{invalid-json\n")
        failed_hook = direct(probe)
        observe(failed_hook, ORDINARY)
        assert b"endpoint refresh failed:" in failed_hook.stderr and TARGET.strip() not in failed_hook.stderr
        assert witness.read_bytes() == b"refresh started\n" * 4
        assert include.read_bytes() == b'HostName "' + TARGET.strip() + b'"\n'
        control_version = launch(root, ["ssh", "-V"], True)
        active_version = launch(root, ["ssh", "-V"])
        assert control_version.returncode == active_version.returncode == 0
        assert (control_version.stdout, control_version.stderr) == (active_version.stdout, active_version.stderr)
        unsupported = Path(temporary) / "unsupported[glob]"
        unsupported.mkdir()
        shutil.copy2(source / "launch.py", unsupported / "launch.py")
        rejected = launch(unsupported, [sys.executable, "-I", "-c", "raise SystemExit(99)"])
        assert rejected.returncode == 2 and not rejected.stdout and b"unsupported SSH Include syntax" in rejected.stderr
        assert not (unsupported / ".runs").exists()
        assert before == {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        assert all(TARGET.strip() not in content for content in before.values())
        print("PASS: real SSH errors/status, false-condition fallback with stale include, private writes, argv/paths, unchanged sources")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    sys.exit(main())
