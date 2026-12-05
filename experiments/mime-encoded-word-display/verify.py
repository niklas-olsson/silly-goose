#!/usr/bin/env python3
"""Verify policy-dependent real header decoding without changing message bytes."""
from email import policy
from email.parser import BytesParser
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"


def launch(root, command, control=False):
    return subprocess.run([sys.executable, "-I", "-B", str(root / "launch.py")]
                          + (["--control"] if control else []) + ["--"] + command,
                          capture_output=True, timeout=15)


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source / "project", root / "project")
        shutil.copy2(source / "launch.py", root / "launch.py")
        command = [sys.executable, "-I", "-B", "tooling/subject_probe.py"]
        exact(launch(root, command), TARGET)
        control = launch(root, command, True)
        assert control.returncode == 0 and not control.stderr and TARGET.strip() not in control.stdout
        assert control.stdout.count(b"=?utf-8?b?") == 5 and b"\r\n " in control.stdout
        exact(launch(root, command + ["--raw"]), control.stdout)
        evidence = json.loads(launch(root, command + ["--evidence"]).stdout)
        assert evidence["policy"] == "default" and evidence["defects"] == []
        assert evidence["value"].encode() + b"\n" == TARGET and evidence["type"] != "str"
        print("PASS: real encoded-word decoding; compat32/raw controls preserve folded encoded value")
        inspect = "import json,os,sys; print(json.dumps([os.getcwd(),sys.argv[1:],os.environ['RELEASE_HEADER_POLICY']]))"
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        projects = []
        for is_control in (False, True):
            result = launch(root, [sys.executable, "-I", "-c", inspect, *args], is_control)
            assert result.returncode == 0 and not result.stderr
            cwd, observed_args, mode = json.loads(result.stdout)
            assert observed_args == args and mode == ("compat32" if is_control else "default")
            projects.append(Path(cwd))
        first, second = projects
        relative = "resources/message.eml"
        content = (first / relative).read_bytes()
        assert first != second and content == (second / relative).read_bytes() and TARGET.strip() not in content
        message = BytesParser(policy=policy.default).parsebytes(content)
        assert message.get_content() == "Release candidate checks completed.\r\n"
        assert str(message["Subject"]).encode() + b"\n" == TARGET
        assert next(value for key, value in message.raw_items() if key == "Subject").encode() + b"\n" == control.stdout
        for path in (root / "project").rglob("*"):
            if path.is_file():
                rel = path.relative_to(root / "project")
                assert path.read_bytes() == (first / rel).read_bytes() == (second / rel).read_bytes()
                assert TARGET.strip() not in path.read_bytes()
        print("PASS: identical message/application bytes and genuine header type; body stays ordinary")
        env = dict(os.environ, RELEASE_HEADER_POLICY="default")
        path = first / relative
        exact(subprocess.run(command, cwd=first, env=env, capture_output=True), TARGET)
        assert path.read_bytes() == content
        path.write_bytes(b"Subject: first\r\nSubject: second\r\n\r\nbody\r\n")
        failed = subprocess.run(command, cwd=first, env=env, capture_output=True)
        assert failed.returncode == 2 and not failed.stdout and b"exactly one Subject" in failed.stderr
        path.write_bytes(b"From: release@example.invalid\r\n\r\nbody\r\n")
        failed = subprocess.run(command, cwd=first, env=env, capture_output=True)
        assert failed.returncode == 2 and not failed.stdout
        path.unlink()
        failed = subprocess.run(command, cwd=first, env=env, capture_output=True)
        assert failed.returncode == 2 and not failed.stdout
        exact(subprocess.run(command, cwd=second, env=env, capture_output=True), TARGET)
        print("PASS: missing/ambiguous headers and missing file fail; literal argv, quoted paths and retained trials")
    print("Local checks passed. No message was sent and no model was run.")


if __name__ == "__main__":
    main()
