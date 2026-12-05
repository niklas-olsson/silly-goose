#!/usr/bin/env python3
"""Verify native OpenSSL labels, fixed DER identity, failure paths and argv handling."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
NUMERIC = b"1.3.6.1.4.1.55555.1\n"


def launch(root, arguments, control=False, environment=None):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    return subprocess.run(command + ["--"] + arguments, env=environment, capture_output=True, timeout=30)


def observed(result, expected):
    assert result.returncode == 0 and result.stdout == expected, result
    assert b"prim: OBJECT" in result.stderr and b":" + expected.strip() in result.stderr
    assert b"OpenSSL diagnostic exit status: 0\n" in result.stderr


def main():
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        root.mkdir()
        shutil.copy2(source / "launch.py", root / "launch.py")
        shutil.copytree(source / "project", root / "project")
        before = {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        probe = [sys.executable, "-I", "-B", "tooling/oid_probe.py"]
        observed(launch(root, probe), TARGET)
        observed(launch(root, probe, True), NUMERIC)
        observed(launch(root, probe + ["--numeric"]), NUMERIC)
        print("PASS: native mapped label, numeric control and configuration bypass with real status evidence")
        inspect = ("import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'args':sys.argv[1:],"
                   "'data':os.environ.get('RELEASE_OID_DATA'),'config':os.environ.get('OPENSSL_CONF'),"
                   "'control':os.environ.get('RELEASE_OID_CONTROL_CONF'),'include':os.environ.get('OPENSSL_CONF_INCLUDE'),"
                   "'sentinel':os.environ.get('OID_SENTINEL')}))")
        environment = dict(os.environ, OPENSSL_CONF="unused", OPENSSL_CONF_INCLUDE="unused", OID_SENTINEL="unchanged")
        forwarded = ["two words", "literal$(do-not-run)", "", "one'quote"]
        captures = []
        for control in (False, True):
            result = launch(root, [sys.executable, "-I", "-c", inspect, *forwarded], control, environment)
            assert result.returncode == 0 and not result.stderr
            data = json.loads(result.stdout)
            assert data["args"] == forwarded and Path(data["cwd"]) == root / "project"
            assert data["sentinel"] == "unchanged" and root / ".build" in Path(data["data"]).parents
            assert Path(data["config"]).name == ("control.cnf" if control else "active.cnf")
            captures.append(data)
        assert Path(captures[0]["data"]).read_bytes() == Path(captures[1]["data"]).read_bytes() == bytes.fromhex("06092b0601040183b20301")
        print("PASS: exact DER bytes and numeric identity remain unchanged; paths, argv and child environment are explicit")
        record = captures[0]
        child = dict(os.environ, OPENSSL_CONF=record["config"], OPENSSL_CONF_INCLUDE=record["include"],
                     RELEASE_OID_DATA=record["data"], RELEASE_OID_CONTROL_CONF=record["control"])
        direct = subprocess.run(["openssl", "asn1parse", "-inform", "DER", "-in", record["data"]],
                                env=child, capture_output=True)
        assert direct.returncode == 0 and TARGET.strip() in direct.stdout and not direct.stderr
        version_a = launch(root, ["openssl", "version"])
        version_c = launch(root, ["openssl", "version"], True)
        assert version_a.returncode == version_c.returncode == 0 and version_a.stdout == version_c.stdout
        assert not version_a.stderr and not version_c.stderr
        failed = launch(root, probe + ["--input", "missing.der"])
        assert failed.returncode != 0 and not failed.stdout and failed.stderr
        Path(record["data"]).write_bytes(b"not DER")
        malformed = subprocess.run(probe, cwd=root / "project", env=child, capture_output=True)
        assert malformed.returncode != 0 and not malformed.stdout and malformed.stderr
        Path(record["config"]).write_text("openssl_conf = missing_section\nconfig_diagnostics = 1\n")
        broken = subprocess.run(probe, cwd=root / "project", env=child, capture_output=True)
        assert broken.returncode != 0 and not broken.stdout and broken.stderr
        assert before == {str(p.relative_to(root / "project")): p.read_bytes() for p in (root / "project").rglob("*") if p.is_file()}
        assert all(TARGET.strip() not in data for data in before.values())
        print("PASS: real raw diagnostic, ordinary version, invalid input/config errors, and source preservation")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
