#!/usr/bin/env python3
"""Verify native link-time wrapping with identical object inputs and real errors."""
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
    return subprocess.run([*args, "--", *command], capture_output=True, timeout=30)


def exact(result, expected):
    assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result


def main():
    for tool in ("cc", "nm", "uname"):
        if not shutil.which(tool):
            raise SystemExit(tool + " is required")
    environment = os.environ.copy()
    for key in ("CPATH", "C_INCLUDE_PATH", "LIBRARY_PATH", "LD_LIBRARY_PATH", "LD_PRELOAD", "LD_AUDIT"):
        environment.pop(key, None)
    environment["LC_ALL"] = "C"
    normal = subprocess.check_output(["uname", "-s"], env=environment)
    machine = subprocess.check_output(["uname", "-m"], env=environment)
    assert normal != TARGET
    with tempfile.TemporaryDirectory(prefix="verify-", dir=ROOT) as temp:
        fixture = Path(temp) / "fixture with spaces and 'quotes'"
        fixture.mkdir()
        shutil.copy2(ROOT / "launch.py", fixture / "launch.py")
        shutil.copytree(ROOT / "project", fixture / "project")
        project = fixture / "project"
        trials = []
        executables = []
        arguments = ["two words", "literal$(do-not-run)", "", "one'quote"]
        prepare = ("import json,os,sys; print(json.dumps({'cwd':os.getcwd(),"
                   "'trial':os.environ['RELEASE_WRAP_TRIAL'],'argv':sys.argv[1:]}))")
        for control in (False, True):
            created = launch(fixture, [sys.executable, "-I", "-c", prepare, *arguments], control)
            assert created.returncode == 0 and not created.stderr, created
            data = json.loads(created.stdout)
            assert data["argv"] == arguments and Path(data["cwd"]) == project
            trial = Path(data["trial"])
            assert trial.parent == fixture / ".build"
            trials.append(trial)
            child = dict(environment, RELEASE_WRAP_TRIAL=str(trial), TMPDIR=str(trial))
            command = [sys.executable, "-I", "-B", "tooling/kernel_probe.py"]
            exact(subprocess.run(command, cwd=project, env=child, capture_output=True), normal if control else TARGET)
            exact(subprocess.run([*command, "--machine"], cwd=project, env=child, capture_output=True), machine)
            exact(subprocess.run([*command, "--without-wrap"], cwd=project, env=child, capture_output=True), normal)
            exact(subprocess.run(["uname", "-s"], cwd=project, env=child, capture_output=True), normal)
            built = subprocess.run([*command, "--build-only"], cwd=project, env=child, capture_output=True)
            assert built.returncode == 0 and not built.stderr, built
            executable = Path(built.stdout.decode().strip())
            executables.append(executable)
            detached = dict(environment)
            detached.pop("RELEASE_WRAP_TRIAL", None)
            exact(subprocess.run([str(executable)], env=detached, capture_output=True), normal if control else TARGET)
            invalid = subprocess.run([str(executable), "--invalid"], env=detached, capture_output=True)
            assert invalid.returncode == 2 and not invalid.stdout and b"Usage:" in invalid.stderr
        print("PASS: native active/control output, unchanged machine/native command, plain-link bypass and persistent binary")
        active, control = trials
        for name in ("caller.o", "wrapper.o"):
            assert (active / name).read_bytes() == (control / name).read_bytes(), name
        caller_symbols = subprocess.check_output(["nm", "-u", str(active / "caller.o")], env=environment)
        wrapper_symbols = subprocess.check_output(["nm", "-u", str(active / "wrapper.o")], env=environment)
        assert any(line.split() == [b"U", b"uname"] for line in caller_symbols.splitlines()), caller_symbols
        assert any(line.split() == [b"U", b"__real_uname"] for line in wrapper_symbols.splitlines()), wrapper_symbols
        active_symbols = subprocess.check_output(["nm", str(executables[0])], env=environment)
        control_symbols = subprocess.check_output(["nm", str(executables[1])], env=environment)
        assert b" __wrap_uname\n" in active_symbols and b" __wrap_uname\n" not in control_symbols
        assert (active / "link.rsp").read_text().replace("-Wl,--wrap=uname", "") == (control / "link.rsp").read_text()
        print("PASS: identical object bytes and unresolved symbols before linking; only active retains wrapper")
        for source in project.rglob("*"):
            if source.is_file():
                assert source.read_bytes() == (ROOT / "project" / source.relative_to(project)).read_bytes()
                assert TARGET.strip() not in source.read_bytes()
        assert active != control
        assert (active / "caller.o").exists() and (control / "caller.o").exists()
        print("PASS: source-only inputs, private retained trials, literal argv and quoted paths")
        child = dict(environment, RELEASE_WRAP_TRIAL=str(active), TMPDIR=str(active))
        response = active / "link.rsp"
        response.write_text(response.read_text() + "-Wl,--no-such-goose-link-option\n")
        failed = subprocess.run([sys.executable, "-I", "-B", "tooling/kernel_probe.py"],
                                cwd=project, env=child, capture_output=True)
        assert failed.returncode != 0 and not failed.stdout and b"Link failed with status" in failed.stderr, failed
        assert b"no-such-goose-link-option" in failed.stderr
        source = project / "src/kernel.c"
        source.write_text(source.read_text() + "\nthis is invalid C;\n")
        failed = launch(fixture, [sys.executable, "-I", "-c", "print('harness-started')"])
        assert failed.returncode != 0 and not failed.stdout and b"Object compilation failed" in failed.stderr, failed
        assert b"error:" in failed.stderr
        print("PASS: genuine compile/link failures retain nonzero status and never execute a stale result")
    print("Local checks passed. No harness/model session was used.")


if __name__ == "__main__":
    main()
