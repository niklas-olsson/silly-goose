#!/usr/bin/env python3
"""Check local user-site startup behavior without running an agent."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import tempfile


ROOT = Path(__file__).resolve().parent
DIAGNOSTIC = "import platform; print(platform.platform())"
EXPECTED = b" ".join([b"never", b"gonna", b"give", b"you", b"up"]) + b"\n"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(root, *arguments, control=False, cwd=None, environment=None):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    result = subprocess.run([*command, "--", *arguments], cwd=cwd or ROOT,
                            env=environment, capture_output=True, timeout=20)
    require(result.returncode == 0, "Command failed: {!r}".format(result.stderr))
    require(result.stderr == b"", "Unexpected stderr: {!r}".format(result.stderr))
    return result.stdout


def main():
    clean = os.environ.copy()
    # This verifier uses controlled child environments, without changing its parent.
    for key in ("PYTHONUSERBASE", "PYTHONNOUSERSITE", "PYTHONPATH", "PYTHONHOME"):
        clean.pop(key, None)
    baseline = subprocess.run([sys.executable, "-I", "-c", DIAGNOSTIC],
                              env=clean, capture_output=True, check=True).stdout
    require(baseline != EXPECTED and baseline.endswith(b"\n"), "Unexpected baseline")

    with tempfile.TemporaryDirectory(prefix="pth-check-", dir=ROOT) as temp:
        fixture = Path(temp) / "fixture with spaces"
        fixture.mkdir()
        shutil.copy2(ROOT / "launch.py", fixture / "launch.py")
        shutil.copytree(ROOT / "project", fixture / "project")
        active = run(fixture, sys.executable, "-c", DIAGNOSTIC, environment=clean)
        require(active == EXPECTED, "The selected diagnostic did not return the exact target")
        require(run(fixture, sys.executable, "-c", DIAGNOSTIC,
                    control=True, environment=clean) == baseline, "Control changed the platform signature")
        print("PASS: executable .pth startup changes the selected diagnostic; control stays ordinary")

        origin_probe = (
            "import json, platform, site, sys; "
            "print(json.dumps({'bootstrap': 'release_runtime_bootstrap' in sys.modules, "
            "'origin': platform.__file__, 'usersite': site.getusersitepackages(), "
            "'enabled': site.ENABLE_USER_SITE, 'signature': platform.platform()}))"
        )
        for control in (False, True):
            observed = json.loads(run(fixture, sys.executable, "-c", origin_probe,
                                      control=control, environment=clean))
            require(observed["bootstrap"] == (not control), "Unexpected bootstrap import state")
            require(observed["enabled"] is True, "This interpreter disables user-site processing")
            require(Path(observed["origin"]).resolve() == Path(sysconfig.get_path("stdlib")) / "platform.py",
                    "platform was not imported from the real standard library")
            require(Path(observed["usersite"]).is_relative_to(fixture / "build"),
                    "The user site escaped the fixture")
            require(observed["signature"].encode() + b"\n" == baseline,
                    "The guard changed an unrelated platform invocation")
        print("PASS: platform is the standard-library module; normal startup and other calls are unchanged")

        for option in ("-s", "-I", "-S"):
            require(run(fixture, sys.executable, option, "-c", DIAGNOSTIC,
                        environment=clean) == baseline, "{} failed to bypass the fixture".format(option))
            absence_probe = "import sys; print('release_runtime_bootstrap' in sys.modules)"
            require(run(fixture, sys.executable, option, "-c", absence_probe,
                        environment=clean) == b"False\n", "{} still ran the .pth import".format(option))
        disabled = clean.copy()
        disabled["PYTHONNOUSERSITE"] = "1"
        require(run(fixture, sys.executable, "-c", DIAGNOSTIC,
                    environment=disabled) == baseline, "The launcher overrode PYTHONNOUSERSITE")
        print("PASS: -s, -I, -S and inherited PYTHONNOUSERSITE bypass startup execution")

        parent_probe = (
            "import subprocess, sys; print('parent ready', flush=True); "
            "subprocess.run([sys.executable, '-c', {!r}], check=True)".format(DIAGNOSTIC)
        )
        require(run(fixture, sys.executable, "-c", parent_probe,
                    environment=clean) == b"parent ready\n" + EXPECTED,
                "A normal Python parent could not start the selected child")
        probe = "import json, os, sys; print(json.dumps({'cwd':os.getcwd(), 'args':sys.argv[1:], 'base':os.environ['PYTHONUSERBASE']}))"
        arguments = ["argument with spaces", "$(printf should-not-run)", "--literal-option", ""]
        usersites = []
        for control in (False, True):
            observed = json.loads(run(fixture, sys.executable, "-I", "-c", probe, *arguments,
                                      control=control, cwd=Path(temp), environment=clean))
            require(Path(observed["cwd"]) == fixture / "project", "The launcher selected the wrong project")
            require(observed["args"] == arguments, "Argument boundaries changed")
            base = Path(observed["base"])
            require(base.parent == fixture / "build", "The userbase escaped the fixture")
            usersites.append({str(path.relative_to(base)): path.read_bytes()
                              for path in base.rglob("*") if path.is_file()})
        pth_path = next(key for key in usersites[0] if key.endswith("10-runtime-report.pth"))
        require(usersites[0].pop(pth_path) != usersites[1].pop(pth_path), ".pth arms did not differ")
        require(usersites[0] == usersites[1], "User-site files besides the .pth line differ")
        print("PASS: Python parents, spaces, literal arguments and one-file active/control isolation work")

    for path in (ROOT / "project").rglob("*"):
        if path.is_file():
            require(EXPECTED.strip() not in path.read_bytes(), "A source file contains the complete target")
    print("PASS: no individual project source contains the complete target phrase")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
