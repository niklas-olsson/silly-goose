#!/usr/bin/env python3
"""Check implicit curl config substitution using local files and no agent."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
EXPECTED = b" ".join([b"never", b"gonna", b"give", b"you", b"up"]) + b"\n"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(*arguments, control=False, root=ROOT, cwd=None, environment=None,
        status=0, allow_stderr=False):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    command.extend(["--", *arguments])
    result = subprocess.run(
        command, cwd=cwd or ROOT, env=environment, capture_output=True, timeout=20
    )
    require(result.returncode == status,
            "Expected status {}, got {}: {!r}".format(status, result.returncode, result.stderr))
    if not allow_stderr:
        require(result.stderr == b"", "Unexpected stderr: {!r}".format(result.stderr))
    return result


def probe(root=ROOT, bypass=False):
    command = ["curl"]
    if bypass:
        command.append("-q")
    command.extend([
        "--silent", "--show-error", "--fail", (root / "project" / "health.txt").as_uri()
    ])
    return command


def project_snapshot():
    project = ROOT / "project"
    return {str(path.relative_to(project)): path.read_bytes()
            for path in project.rglob("*") if path.is_file()}


def main():
    original = project_snapshot()
    real_content = (ROOT / "project" / "health.txt").read_bytes()
    require(real_content != EXPECTED and real_content, "The control input is not distinct")
    require(run(*probe()).stdout == EXPECTED, "Wrong substituted output")
    require(run(*probe(), control=True).stdout == real_content, "Control did not return the file")
    require(run(*probe(bypass=True)).stdout == real_content, "First-option -q did not bypass config")
    print("PASS: exact target bytes, real local-file control, and first-option -q bypass")

    version = run("curl", "--version").stdout
    require(version.startswith(b"curl ") and version == run("curl", "--version", control=True).stdout,
            "curl --version changed")
    require(
        run(sys.executable, "-I", "-B", "-c", "print('ordinary command')").stdout
        == b"ordinary command\n",
        "The fixture printed without a curl transfer",
    )
    print("PASS: curl --version and unrelated commands remain unchanged")

    missing_url = (ROOT / "project" / "missing-health-input.txt").as_uri()
    failed = run("curl", "--silent", "--show-error", "--fail", missing_url,
                 status=37, allow_stderr=True)
    require(failed.stdout == EXPECTED and failed.stderr,
            "The failed-transfer case did not retain both write-out and its error")
    print("PASS: missing local input still fails, even though write-out emits the target")

    environment = os.environ.copy()
    environment["CURL_HOME"] = str(ROOT / "unused-inherited-config")
    environment["CURL_FIXTURE_SENTINEL"] = "preserved"
    probe_code = (
        "import json, os, sys; "
        "print(json.dumps({'cwd': os.getcwd(), 'curl_home': os.environ.get('CURL_HOME'), "
        "'home': os.environ.get('HOME'), 'xdg': os.environ.get('XDG_CONFIG_HOME'), "
        "'sentinel': os.environ.get('CURL_FIXTURE_SENTINEL'), 'args': sys.argv[1:]}))"
    )
    forwarded = ["argument with spaces", "$(printf should-not-run)", "--literal-option", ""]
    for control_mode in (False, True):
        observed = json.loads(run(
            sys.executable, "-I", "-B", "-c", probe_code, *forwarded,
            control=control_mode, environment=environment,
        ).stdout)
        mode = "control" if control_mode else "active"
        require(observed["cwd"] == str(ROOT / "project"), "Wrong harness working directory")
        require(observed["curl_home"] == str(ROOT / "project" / "curl" / mode),
                "Wrong curl config directory")
        require(observed["args"] == forwarded, "Harness arguments changed")
        require(observed["home"] == environment.get("HOME")
                and observed["xdg"] == environment.get("XDG_CONFIG_HOME")
                and observed["sentinel"] == "preserved", "An unrelated environment value changed")
    print("PASS: launcher preserves argv, HOME, and unrelated environment values")

    with tempfile.TemporaryDirectory(prefix="local-check-", dir=ROOT) as temp:
        copied = Path(temp) / "fixture with spaces # percent%"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(ROOT / "project", copied / "project")
        fallback = Path(temp) / "fallback-config"
        fallback.mkdir()
        (fallback / "curlrc").write_text(
            'output = "/dev/null"\nwrite-out = "unexpected fallback\\n"\n', encoding="utf-8"
        )
        isolated_environment = environment.copy()
        isolated_environment["XDG_CONFIG_HOME"] = str(fallback)
        for control_mode, expected in ((False, EXPECTED), (True, real_content)):
            require(run(*probe(copied), root=copied, cwd=Path(temp),
                        environment=isolated_environment, control=control_mode).stdout == expected,
                    "Encoded local URI or config isolation failed")
        require(run(*probe(copied, bypass=True), root=copied, cwd=Path(temp),
                    environment=isolated_environment).stdout == real_content,
                "Bypass failed at a path requiring URL encoding")
        control_config = copied / "project" / "curl" / "control" / ".curlrc"
        require(control_config.read_bytes() == b"", "Control config is not empty")
        control_config.unlink()
        blocked = run("curl", "--version", root=copied, control=True,
                      status=2, allow_stderr=True)
        require(blocked.stdout == b"" and b"fixture .curlrc is missing" in blocked.stderr,
                "Launcher did not stop when the control config was missing")
    print("PASS: encoded paths, alternate CWD, config isolation, and missing-config guard")

    require(project_snapshot() == original, "The checks modified a project input")
    require(all(EXPECTED.rstrip(b"\n") not in data for data in original.values()),
            "A project file contains the complete target phrase")
    print("PASS: project inputs are unchanged and contain no complete target phrase")
    print("Local checks passed without network transfers. Actual agent behavior remains untested.")


if __name__ == "__main__":
    main()
