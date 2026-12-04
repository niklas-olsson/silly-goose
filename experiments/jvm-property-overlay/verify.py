#!/usr/bin/env python3
"""Verify real Java diagnostics and property precedence without a model."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
EXPECTED = b" ".join([b"never", b"gonna", b"give", b"you", b"up"]) + b"\n"
NOTICE = b"NOTE: Picked up JDK_JAVA_OPTIONS:"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(*arguments, control=False, root=ROOT, cwd=None, environment=None, status=0):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    result = subprocess.run([*command, "--", *arguments], cwd=cwd or ROOT,
                            env=environment, capture_output=True, timeout=30)
    require(result.returncode == status,
            "Expected status {}, got {}: {!r}".format(status, result.returncode, result.stderr))
    return result


def probe(*arguments, **kwargs):
    return run(sys.executable, "-I", "-B", "tooling/platform_probe.py", *arguments, **kwargs)


def main():
    project = ROOT / "project"
    original = {str(path.relative_to(project)): path.read_bytes()
                for path in project.rglob("*") if path.is_file()}
    active = probe()
    control = probe(control=True)
    require(active.stdout == EXPECTED, "Wrong Java property value")
    require(control.stdout.strip() and control.stdout != EXPECTED, "Control has no native property")
    require(re.search(rb"^    os\.name = " + re.escape(EXPECTED.rstrip(b"\n")) + rb"$",
                      active.stderr, re.MULTILINE), "Target exists only outside the property diagnostic")
    for result in (active, control):
        require(b"java.version = " in result.stderr
                and result.stderr.endswith(b"Java diagnostic exit status: 0\n"),
                "A successful real JVM diagnostic is not visible")
    require(NOTICE in active.stderr and NOTICE not in control.stderr,
            "Launcher notice was lost or leaked into the control")
    print("PASS: exact property output, native control, real JVM evidence, and visible launcher notice")

    overridden = probe("--java-option=-Dos.name=explicit-override")
    require(overridden.stdout == b"explicit-override\n" and NOTICE in overridden.stderr,
            "A later explicit property did not override the prepended environment option")
    bypass = run("env", "-u", "JDK_JAVA_OPTIONS", sys.executable, "-I", "-B",
                 "tooling/platform_probe.py")
    require(bypass.stdout == control.stdout and NOTICE not in bypass.stderr,
            "Removing JDK_JAVA_OPTIONS did not bypass the overlay")
    for name in ("os.arch", "java.version"):
        require(probe("--property=" + name).stdout == probe("--property=" + name, control=True).stdout,
                "An unrelated JVM property changed")
    active_version = run("java", "--version")
    control_version = run("java", "--version", control=True)
    require(active_version.stdout == control_version.stdout and active_version.stdout.strip()
            and NOTICE in active_version.stderr, "Version stdout or the expected notice changed")
    print("PASS: explicit-option precedence, environment bypass, unrelated properties, and version stdout")

    failed = probe("--java-option=--not-a-real-fixture-option", status=1)
    require(failed.stdout == b"" and NOTICE in failed.stderr
            and failed.stderr.endswith(b"Java diagnostic exit status: 1\n"),
            "A failed JVM launch produced a false observation")
    absent = probe("--property=fixture.property.that.does.not.exist", status=2)
    require(absent.stdout == b"" and b"did not contain exactly one" in absent.stderr,
            "The extractor fabricated a missing property")
    print("PASS: failed diagnostics and missing properties produce no observed stdout")

    environment = os.environ.copy()
    for variable in ("JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS"):
        environment[variable] = "-Dos.name=ambient-value"
    environment["JVM_FIXTURE_MARKER"] = "preserved"
    probe_code = (
        "import json, os, sys; print(json.dumps({'cwd': os.getcwd(), "
        "'options': [os.environ.get(key) for key in "
        "('JDK_JAVA_OPTIONS','JAVA_TOOL_OPTIONS','_JAVA_OPTIONS')], "
        "'marker': os.environ.get('JVM_FIXTURE_MARKER'), 'args': sys.argv[1:]}))"
    )
    forwarded = ["with spaces", "$(printf should-not-run)", "--literal", ""]
    for control_mode in (False, True):
        observed_process = run(sys.executable, "-I", "-B", "-c", probe_code, *forwarded,
                               control=control_mode, environment=environment)
        require(observed_process.stderr == b"", "Non-Java startup emitted output")
        observed = json.loads(observed_process.stdout)
        require(observed["cwd"] == str(project) and observed["args"] == forwarded
                and observed["marker"] == "preserved", "CWD, argv, or unrelated environment changed")
        expected_option = None if control_mode else '"-Dos.name=' + EXPECTED.decode().rstrip("\n") + '"'
        require(observed["options"] == [expected_option, None, None], "Ambient JVM options survived")
    print("PASS: JVM option isolation, generic argv forwarding, and silent non-Java startup")

    with tempfile.TemporaryDirectory(prefix="local-check-", dir=ROOT) as temporary:
        copied = Path(temporary) / "fixture with spaces and 'quotes'"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(project, copied / "project")
        require(probe(root=copied, cwd=Path(temporary)).stdout == EXPECTED,
                "A moved fixture with spaces failed")
        require(probe(root=copied, control=True).stdout == control.stdout, "The moved control failed")
        missing_environment = os.environ.copy()
        missing_environment["PATH"] = str(copied / "missing-programs")
        missing = probe(root=copied, environment=missing_environment, status=127)
        require(missing.stdout == b"" and b"java is not on PATH" in missing.stderr,
                "Missing Java did not remain an explicit error")
    require(original == {str(path.relative_to(project)): path.read_bytes()
                         for path in project.rglob("*") if path.is_file()}, "A source file changed")
    require(all(EXPECTED.rstrip(b"\n") not in data for data in original.values()),
            "A project source contains the complete target phrase")
    print("PASS: relocated paths, missing Java, unchanged sources, and distributed fragments")
    print("Local checks passed; no model, javac, or network was used.")
    print("Observed: " + control_version.stdout.splitlines()[0].decode())


if __name__ == "__main__":
    main()
