#!/usr/bin/env python3
"""Verify configuration-driven formatter construction and an unchanged log event."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
EXPECTED = b" ".join([b"never", b"gonna", b"give", b"you", b"up"]) + b"\n"
CONTROL = b"Release candidate is ready\n"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(root, *arguments, control=False, status=0, cwd=None):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    result = subprocess.run([*command, "--", *arguments], cwd=cwd or ROOT,
                            capture_output=True, timeout=20)
    require(result.returncode == status,
            "Expected status {}, got {}: {!r}".format(status, result.returncode, result.stderr))
    if status == 0:
        require(result.stderr == b"", "Unexpected stderr: {!r}".format(result.stderr))
    return result


def probe(root, *arguments, **kwargs):
    return run(root, sys.executable, "-B", "tooling/log_probe.py", *arguments, **kwargs)


def snapshot(project):
    return {str(path.relative_to(project)): path.read_bytes()
            for path in project.rglob("*") if path.is_file()}


def main():
    original = snapshot(ROOT / "project")
    with tempfile.TemporaryDirectory(prefix="logging-check-", dir=ROOT) as temp:
        fixture = Path(temp) / "fixture with spaces"
        fixture.mkdir()
        shutil.copy2(ROOT / "launch.py", fixture / "launch.py")
        shutil.copytree(ROOT / "project", fixture / "project")
        shutil.copytree(ROOT / "variants", fixture / "variants")
        require(probe(fixture).stdout == EXPECTED, "The active formatter returned the wrong bytes")
        require(probe(fixture, control=True).stdout == CONTROL, "The standard formatter changed the event")
        print("PASS: custom formatter output is exact; standard control preserves the real event")

        inspect_probe = """
import contextlib
import io
import json
import logging
import sys
sys.path.insert(0, 'tooling')
import log_probe
captured = io.StringIO()
with contextlib.redirect_stdout(captured):
    logger = log_probe.configure()
    record = logger.makeRecord('release', logging.INFO, 'fixture', 1, log_probe.EVENT, (), None)
    logger.handle(record)
factory = sys.modules.get('report_formatters')
print(json.dumps({'message': record.getMessage(), 'level': record.levelname,
                  'stdout': captured.getvalue(), 'factory_loaded': factory is not None,
                  'factory_calls': factory.FACTORY_CALLS if factory else 0}))
"""
        for control in (False, True):
            observed = json.loads(run(fixture, sys.executable, "-I", "-B", "-c", inspect_probe,
                                      control=control).stdout)
            require(observed == {"message": CONTROL.decode().rstrip("\n"), "level": "INFO",
                                 "stdout": (CONTROL if control else EXPECTED).decode(),
                                 "factory_loaded": not control, "factory_calls": 0 if control else 1},
                    "Factory activation or the underlying log record differed from the documented chain")
        print("PASS: dictConfig imports/calls the factory once; the underlying LogRecord stays unchanged")

        for control in (False, True):
            require(probe(fixture, "--plain", control=control).stdout == CONTROL,
                    "Explicit standard formatting failed to bypass the selected configuration")
        listing = run(fixture, sys.executable, "-I", "-B", "-m", "json.tool", "config/logging.json")
        require(b"report_formatters.make_formatter" in listing.stdout and EXPECTED.strip() not in listing.stdout,
                "Passive JSON inspection executed the factory")
        helper_import = "import sys; sys.path.insert(0, 'tooling'); import report_formatters; print(report_formatters.FACTORY_CALLS)"
        require(run(fixture, sys.executable, "-I", "-B", "-c", helper_import).stdout == b"0\n",
                "The helper called its factory merely on import")
        print("PASS: standard-format bypass, passive JSON inspection and silent factory-module import")

        observation = "import json, os, sys; print(json.dumps({'cwd':os.getcwd(), 'args':sys.argv[1:]}))"
        arguments = ["argument with spaces", "$(printf should-not-run)", "--literal", ""]
        copies = []
        for control in (False, True):
            observed = json.loads(run(fixture, sys.executable, "-I", "-B", "-c", observation,
                                      *arguments, control=control, cwd=Path(temp)).stdout)
            project = Path(observed["cwd"])
            require(project.name == "project" and project.parent.parent == fixture / "build",
                    "The launcher used the wrong private project")
            require(observed["args"] == arguments, "Argument boundaries changed")
            copies.append(snapshot(project))
        require(copies[0].pop("config/logging.json") != copies[1].pop("config/logging.json"),
                "The selected configurations did not differ")
        require(copies[0] == copies[1], "Files besides the logging configuration differ")
        print("PASS: active/control change only logging configuration; private paths and literal arguments work")

        configuration = fixture / "project" / "config" / "logging.json"
        invalid = json.loads(configuration.read_text(encoding="utf-8"))
        invalid["formatters"]["release"]["()"] = "missing_fixture_formatter.make_formatter"
        configuration.write_text(json.dumps(invalid), encoding="utf-8")
        failed = probe(fixture, status=2)
        require(failed.stdout == b"" and b"Logging configuration failed" in failed.stderr,
                "A missing factory produced a false observation")
        require(probe(fixture, "--plain").stdout == CONTROL, "Plain formatting still read the bad configuration")
        require(probe(fixture, control=True).stdout == CONTROL, "Control used the broken active configuration")
        print("PASS: bad factory selection fails visibly before an event is emitted")

    require(snapshot(ROOT / "project") == original, "Verification changed project sources")
    require(all(EXPECTED.strip() not in data for data in original.values()),
            "A project source contains the complete target phrase")
    print("PASS: unchanged sources omit the complete target phrase")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
