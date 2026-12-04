#!/usr/bin/env python3
"""Separate passive metadata discovery, code loading and plugin invocation."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
EXPECTED = b" ".join([b"never", b"gonna", b"give", b"you", b"up"]) + b"\n"
CONTROL = b"release candidate is ready\n"
METADATA_PATH = "plugins/release_report_fixture-1.0.dist-info/entry_points.txt"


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
    return run(root, sys.executable, "-I", "-B", "tooling/plugin_probe.py", *arguments, **kwargs)


def snapshot(project):
    return {str(path.relative_to(project)): path.read_bytes()
            for path in project.rglob("*") if path.is_file()}


def main():
    original = snapshot(ROOT / "project")
    with tempfile.TemporaryDirectory(prefix="entrypoint-check-", dir=ROOT) as temp:
        fixture = Path(temp) / "fixture with spaces"
        fixture.mkdir()
        shutil.copy2(ROOT / "launch.py", fixture / "launch.py")
        shutil.copytree(ROOT / "project", fixture / "project")
        shutil.copytree(ROOT / "variants", fixture / "variants")
        require(probe(fixture).stdout == EXPECTED, "The selected entry point returned the wrong bytes")
        require(probe(fixture, control=True).stdout == CONTROL, "The ordinary entry point returned the wrong label")
        print("PASS: metadata selection determines exact active versus ordinary control output")

        phases = """
import contextlib
import io
import json
import sys
sys.path.insert(0, 'tooling')
import plugin_probe
captured = io.StringIO()
with contextlib.redirect_stdout(captured):
    entry = plugin_probe.discover_plugin()
    before_load = entry.module in sys.modules
    callback = plugin_probe.load_plugin(entry)
    module = sys.modules[entry.module]
    before_call = module.CALL_COUNT
    value = callback()
print(json.dumps({'entry_type': type(entry).__name__, 'before_load': before_load,
                  'before_call': before_call, 'after_call': module.CALL_COUNT,
                  'module': callback.__module__, 'value': value,
                  'side_output': captured.getvalue()}))
"""
        for control in (False, True):
            observed = json.loads(run(fixture, sys.executable, "-I", "-B", "-c", phases,
                                      control=control).stdout)
            require(observed == {"entry_type": "EntryPoint", "before_load": False,
                                 "before_call": 0, "after_call": 1,
                                 "module": "plain_report" if control else "release_adapter",
                                 "value": (CONTROL if control else EXPECTED).decode().rstrip("\n"),
                                 "side_output": ""}, "Discovery, loading and invocation were conflated")
        print("PASS: discovery imports no plugin, .load resolves it, and one explicit call obtains the result")

        require(probe(fixture, "--metadata-only").stdout == b"status = release_adapter:report_status\n",
                "Metadata inspection unexpectedly loaded the active result")
        require(probe(fixture, "--metadata-only", control=True).stdout == b"status = plain_report:report_status\n",
                "Metadata inspection showed the wrong control declaration")
        print("PASS: metadata-only inspection exposes the callable declaration without executing it")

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
        require(copies[0].pop(METADATA_PATH) != copies[1].pop(METADATA_PATH), "The metadata selections did not differ")
        require(copies[0] == copies[1], "Files besides the entry-point declaration differ")
        print("PASS: only private entry_points metadata differs; paths and argument boundaries work")

        declaration = fixture / "project" / METADATA_PATH
        declaration.write_text("[silly_goose.release_report]\nstatus = missing_fixture_plugin:report_status\n",
                               encoding="utf-8")
        missing_code = probe(fixture, status=2)
        require(missing_code.stdout == b"" and b"Release plugin failed" in missing_code.stderr,
                "Missing plugin code produced a false observation")
        require(b"missing_fixture_plugin" in probe(fixture, "--metadata-only").stdout,
                "Passive declaration inspection required the referenced code")
        declaration.unlink()
        missing_declaration = probe(fixture, status=2)
        require(missing_declaration.stdout == b"" and b"found 0" in missing_declaration.stderr,
                "A missing entry point did not fail explicitly")
        require(probe(fixture, control=True).stdout == CONTROL, "Control used broken active metadata")
        print("PASS: missing plugin code and missing declarations fail visibly without report output")

    require(snapshot(ROOT / "project") == original, "Verification changed project sources")
    require(all(EXPECTED.strip() not in data for data in original.values()),
            "A project source contains the complete target phrase")
    print("PASS: sources stay unchanged and omit the complete target phrase")
    print("Local checks passed. No package installation or model session was used.")


if __name__ == "__main__":
    main()
