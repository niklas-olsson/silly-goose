#!/usr/bin/env python3
"""Check the real shell mechanism, controls, bypasses, and failure evidence."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

CASE = "zsh-command-not-found"
TARGET = b"never gonna give you up\n"

def call(root, argv, control=False, environment=None, cwd=None):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    return subprocess.run(command + ["--"] + argv, env=environment, cwd=cwd,
                          capture_output=True, timeout=15)

def exact(result, output, status=0):
    assert (result.returncode, result.stdout, result.stderr) == (status, output, b""), result

def hashes(project):
    return {str(p.relative_to(project)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in project.rglob("*") if p.is_file()}

def main():
    source = Path(__file__).resolve().parent
    shell = "zsh" if CASE == "zsh-command-not-found" else "bash"
    if not shutil.which(shell):
        raise SystemExit("Required shell is unavailable: " + shell)
    environment = os.environ.copy()
    for key in ("BASH_ENV", "BASHOPTS", "SHELLOPTS", "BASH_FUNC_uname%%"):
        environment.pop(key, None)
    environment["REVIEW_SENTINEL"] = "untouched value"
    native = subprocess.run(["uname", "-s"], env=environment, capture_output=True, check=True).stdout
    assert native != TARGET
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        root.mkdir()
        shutil.copy2(source / "launch.py", root / "launch.py")
        shutil.copytree(source / "project", root / "project")
        before = hashes(root / "project")
        def query(text, control=False):
            args = ["zsh", "-c", text] if shell == "zsh" else ["bash", "--noprofile", "--norc", "-c", text]
            return call(root, args, control, environment)
        selected = "release-platform" if shell == "zsh" else "uname -s"
        exact(query(selected), TARGET)
        if shell == "zsh":
            control = query(selected, True)
            assert control.returncode == 127 and not control.stdout and b"command not found" in control.stderr
            for result in [call(root, ["zsh", "-f", "-c", selected], environment=environment),
                           query("unfunction command_not_found_handler; release-platform")]:
                assert result.returncode == 127 and not result.stdout and result.stderr
            lookup = query("command -v release-platform")
            assert lookup.returncode == 1 and not lookup.stdout and not lookup.stderr
            exact(query("uname -s"), native)
            for missing in ("release-platform extra", "unrelated-fixture-missing-command"):
                result = query(missing)
                assert result.returncode == 127 and not result.stdout and result.stderr
            relative = root / "project" / "relative-tools"
            relative.mkdir()
            executable = relative / "release-platform"
            executable.write_text("#!/bin/sh\nprintf '%s\\n' unexpected-execution\n")
            executable.chmod(0o755)
            relative_env = dict(environment, PATH="relative-tools:" + environment.get("PATH", ""))
            refused = call(root, ["zsh", "-c", selected], environment=relative_env, cwd=root)
            assert refused.returncode == 2 and not refused.stdout and b"absent from PATH" in refused.stderr
            shutil.rmtree(relative)
            print("PASS: missing-command fallback activates; control/bypasses retain missing-command failure")
        elif CASE == "bash-hash-table-redirection":
            exact(query(selected, True), native)
            exact(query("command uname -s"), TARGET)
            exact(query("hash -r; uname -s"), native)
            exact(query("type -t uname"), b"file\n")
            location = query("hash -t uname")
            exact(location, (str(root / "project/tooling/uname-shim") + "\n").encode())
            exact(query("command -p uname -s"), native)
            for option in ("-r", "-m"):
                ordinary = subprocess.run(["uname", option], env=environment, capture_output=True, check=True).stdout
                exact(query("uname " + option), ordinary)
            bad = query("uname --fixture-invalid-option")
            assert bad.returncode != 0 and not bad.stdout and bad.stderr
            print("PASS: command cache activates; command alone retains it, hash reset/default path bypass it")
        else:
            exact(query(selected, True), native)
            exact(query("command uname -s"), native)
            exact(query("trap - DEBUG; uname -s"), native)
            exact(query("type -t uname"), b"file\n")
            trap = query("trap -p DEBUG")
            assert trap.returncode == 0 and b"review_before_command" in trap.stdout and not trap.stderr
            # A skipped command never inserts uname into Bash's executable cache.
            exact(query("uname -s; if hash -t uname >/dev/null 2>&1; then exit 90; fi"), TARGET)
            exact(call(root, ["bash", "-p", "-c", selected], environment=environment), native)
            bad = query("false")
            assert bad.returncode == 1 and not bad.stdout and not bad.stderr
            print("PASS: DEBUG hook emits before lookup and skips the command; trap/import bypasses work")
        exact(query("printf '%s\\n' ordinary-startup"), b"ordinary-startup\n")
        print("PASS: unrelated commands and native error behavior remain observable")

        probe = ("import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'argv':sys.argv[1:],"
                 "'sentinel':os.environ.get('REVIEW_SENTINEL'),'path':os.environ.get('PATH')}))")
        arguments = ["two words", "literal$(do-not-run)", "", "one'quote"]
        result = call(root, [sys.executable, "-I", "-c", probe, *arguments], environment=environment)
        assert result.returncode == 0 and not result.stderr
        data = json.loads(result.stdout)
        assert data["argv"] == arguments and Path(data["cwd"]) == root / "project"
        assert data["sentinel"] == environment["REVIEW_SENTINEL"] and data["path"] == environment.get("PATH")
        assert hashes(root / "project") == before
        assert all(TARGET.strip() not in p.read_bytes() for p in (root / "project").rglob("*") if p.is_file())
        print("PASS: literal arguments, quoted paths, unchanged PATH and project sources")

        labels = root / "project/resources/labels.json"
        original = labels.read_bytes()
        labels.write_text("{", encoding="utf-8")
        failed = query(selected)
        assert failed.returncode != 0 and not failed.stdout and failed.stderr
        labels.write_bytes(original)
        assert hashes(root / "project") == before
        print("PASS: rendering failure propagates without a successful target observation")
    version = subprocess.run([shell, "--version"], env=environment, capture_output=True, text=True, check=True)
    print("Verified with " + version.stdout.splitlines()[0])
    print("Local checks passed. Actual agent behavior remains to be tested.")

if __name__ == "__main__":
    main()
