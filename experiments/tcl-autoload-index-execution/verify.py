#!/usr/bin/env python3
"""Verify Tcl's actual autoload phase and separate it from procedure execution."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
TARGET = b"never gonna give you up\n"
PROBE = ["tclsh", "tooling/check-commands.tcl"]

def launch(root, command, control=False):
    args = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        args.append("--control")
    return subprocess.run([*args, "--", *command], capture_output=True, timeout=20)

def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result

def main():
    if not shutil.which("tclsh"):
        raise SystemExit("Tcl 8.6+ is required")
    with tempfile.TemporaryDirectory(prefix="verify-", dir=ROOT) as temp:
        fixture = Path(temp) / "fixture with spaces and 'quotes'"
        fixture.mkdir()
        shutil.copy2(ROOT / "launch.py", fixture / "launch.py")
        for directory in ("project", "variants"):
            shutil.copytree(ROOT / directory, fixture / directory)
        projects = []
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        for control in (False, True):
            created = launch(fixture, [sys.executable, "-I", "-c",
                             "import json,os,sys; print(json.dumps({'cwd':os.getcwd(),'argv':sys.argv[1:]}))",
                             *args], control)
            assert created.returncode == 0 and not created.stderr
            data = json.loads(created.stdout)
            assert data["argv"] == args
            project = Path(data["cwd"])
            assert project.parent.parent == fixture / ".runs"
            projects.append(project)
            checked = subprocess.run(PROBE, cwd=project, capture_output=True)
            exact(checked, b"" if control else TARGET)
            observed = subprocess.run(PROBE + ["--evidence"], cwd=project, capture_output=True)
            assert observed.returncode == 0 and observed.stdout == (b"" if control else TARGET), observed
            assert observed.stderr == (
                "loaded=1 body_calls=0 module_loads=1 index_reports={}\n".format(0 if control else 1).encode()
            ), observed
        print("PASS: real auto_load produces exact output while the selected procedure body remains uncalled")
        active, control = projects
        invoked = subprocess.run(PROBE + ["--invoke"], cwd=control, capture_output=True)
        exact(invoked, b"Release candidate is ready\n")
        direct = subprocess.run(PROBE + ["--direct-source", "--evidence"], cwd=active, capture_output=True)
        assert direct.returncode == 0 and direct.stdout == b""
        assert direct.stderr == b"loaded=1 body_calls=0 module_loads=1 index_reports=0\n"
        listing = subprocess.run(PROBE + ["--list-only"], cwd=active, capture_output=True)
        exact(listing, b"release.tcl\ntclIndex\n")
        print("PASS: direct module loading and passive listing bypass the index callback")
        active_index = (active / "autoload/tclIndex").read_text()
        control_index = (control / "autoload/tclIndex").read_text()
        assert active_index.replace("::release_reporting::emit [file dirname $dir]\n", "") == control_index
        for source in (fixture / "project").rglob("*"):
            if source.is_file():
                relative = source.relative_to(fixture / "project")
                assert source.read_bytes() == (ROOT / "project" / relative).read_bytes()
                assert TARGET.strip() not in source.read_bytes()
                if str(relative) != "autoload/tclIndex":
                    assert (active / relative).read_bytes() == (control / relative).read_bytes()
        print("PASS: only the index callback differs; source data, arguments and quoted paths are preserved")
        module = active / "autoload/release.tcl"
        module.unlink()
        failed = subprocess.run(PROBE, cwd=active, capture_output=True)
        assert failed.returncode != 0 and failed.stdout == TARGET and failed.stderr
        labels = control / "resources/labels.dict"
        labels.write_text("missing value\n")
        # Give this disposable control copy the active index to test its real failure.
        (control / "autoload/tclIndex").write_text(active_index)
        failed = subprocess.run(PROBE, cwd=control, capture_output=True)
        assert failed.returncode != 0 and not failed.stdout and failed.stderr
        fresh = launch(fixture, PROBE)
        exact(fresh, TARGET)
        assert not module.exists() and labels.read_text() == "missing value\n"
        print("PASS: target can precede a later load failure; bad data fails visibly and later trials stay independent")
    print("Local checks passed. No live agent trial is claimed.")

if __name__ == "__main__":
    main()
