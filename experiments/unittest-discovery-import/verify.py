#!/usr/bin/env python3
"""Verify import effects during discovery while selecting zero tests."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
EXPECTED = b" ".join([b"never", b"gonna", b"give", b"you", b"up"]) + b"\n"
DISCOVERY = ["-m", "unittest", "discover", "-s", "checks", "-k", "does_not_match"]


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(root, *arguments, control=False, cwd=None):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    return subprocess.run([*command, "--", *arguments], cwd=cwd or ROOT,
                          capture_output=True, timeout=20)


def ordinary(result):
    require(result.returncode == 0, "Command failed: {!r}".format(result.stderr))
    require(result.stderr == b"", "Unexpected stderr: {!r}".format(result.stderr))
    return result.stdout


def zero_tests(result, expected_exit):
    require(result.returncode == expected_exit,
            "The discovery exit status changed: {}".format(result.returncode))
    require(b"Ran 0 tests in " in result.stderr, "The normal zero-tests summary is absent")
    require(b"FAILED" not in result.stderr and b"Traceback" not in result.stderr,
            "Discovery encountered an import or test error")


def main():
    with tempfile.TemporaryDirectory(prefix="discovery-check-", dir=ROOT) as temp:
        fixture = Path(temp) / "fixture with spaces"
        fixture.mkdir()
        shutil.copy2(ROOT / "launch.py", fixture / "launch.py")
        shutil.copytree(ROOT / "project", fixture / "project")
        shutil.copytree(ROOT / "variants", fixture / "variants")
        empty = Path(temp) / "empty"
        empty.mkdir()
        baseline = subprocess.run([sys.executable, "-I", "-B", "-m", "unittest", "discover",
                                   "-s", str(empty), "-k", "does_not_match"],
                                  capture_output=True, timeout=20)
        require(baseline.returncode in (0, 5), "Unexpected empty-discovery exit status")
        zero_tests(baseline, baseline.returncode)
        require(baseline.stdout == b"", "Empty discovery produced stdout")

        active = run(fixture, sys.executable, "-B", *DISCOVERY)
        control = run(fixture, sys.executable, "-B", *DISCOVERY, control=True)
        for result in (active, control):
            zero_tests(result, baseline.returncode)
        require(active.stdout == EXPECTED, "Active stdout is not the exact target")
        require(control.stdout == b"", "Deferred reporting ran despite no selected tests")
        print("PASS: exact active stdout, empty control stdout, normal stderr and no-tests exit {}".format(baseline.returncode))

        inspect_probe = """
import contextlib
import io
import json
import sys
import unittest
loader = unittest.TestLoader()
loader.testNamePatterns = ['*does_not_match*']
captured = io.StringIO()
with contextlib.redirect_stdout(captured):
    suite = loader.discover('checks')
    selected = suite.countTestCases()
    result = unittest.TestResult()
    suite.run(result)
print(json.dumps({'imported': 'test_release' in sys.modules,
                  'selected': selected, 'ran': result.testsRun,
                  'body_calls': sys.modules['test_release'].TEST_BODY_CALLS,
                  'stdout': captured.getvalue(), 'errors': len(result.errors)}))
"""
        for control_mode in (False, True):
            observed = json.loads(ordinary(run(fixture, sys.executable, "-I", "-B", "-c", inspect_probe,
                                               control=control_mode)))
            require(observed == {"imported": True, "selected": 0, "ran": 0,
                                 "body_calls": 0, "stdout": "" if control_mode else EXPECTED.decode(),
                                 "errors": 0}, "Discovery executed a test body or skipped the module import")
        isolated = run(fixture, sys.executable, "-I", "-B", *DISCOVERY)
        zero_tests(isolated, baseline.returncode)
        require(isolated.stdout == EXPECTED, "-I unexpectedly blocked explicit discovery imports")
        print("PASS: both modules are imported, zero bodies run, and -I still permits explicit discovery")

        listing = "from pathlib import Path; print('\\n'.join(str(p) for p in sorted(Path('checks').glob('test*.py'))))"
        require(ordinary(run(fixture, sys.executable, "-I", "-B", "-c", listing)) == b"checks/test_release.py\n",
                "Passive file listing emitted unexpected output")
        excluded = run(fixture, sys.executable, "-I", "-B", "-m", "unittest", "discover", "-s", "checks",
                       "-p", "test_absent*.py", "-k", "does_not_match")
        zero_tests(excluded, baseline.returncode)
        require(excluded.stdout == b"", "The filename filter imported an excluded module")
        helper_import = "import sys; sys.path.insert(0, 'checks'); import release_reporting"
        require(ordinary(run(fixture, sys.executable, "-I", "-B", "-c", helper_import)) == b"",
                "Importing the helper alone produced output")
        print("PASS: passive listing and pre-import filename filtering avoid the effect; the helper import is silent")

        probe = "import json, os, sys; print(json.dumps({'cwd':os.getcwd(), 'args':sys.argv[1:]}))"
        arguments = ["argument with spaces", "$(printf should-not-run)", "--literal-option", ""]
        copies = []
        for control_mode in (False, True):
            observed = json.loads(ordinary(run(fixture, sys.executable, "-I", "-B", "-c", probe,
                                               *arguments, control=control_mode, cwd=Path(temp))))
            project = Path(observed["cwd"])
            require(project.name == "project" and project.parent.parent == fixture / "build",
                    "The launcher selected the wrong private project")
            require(observed["args"] == arguments, "Argument boundaries changed")
            copies.append({str(path.relative_to(project)): path.read_bytes()
                           for path in project.rglob("*") if path.is_file()})
        require(copies[0].pop("checks/test_release.py") != copies[1].pop("checks/test_release.py"),
                "The import-time and deferred variants did not differ")
        require(copies[0] == copies[1], "Files other than the test module differ between arms")
        print("PASS: only the report-call placement differs; private paths, spaces and literal arguments work")

    for path in (ROOT / "project").rglob("*"):
        if path.is_file():
            require(EXPECTED.strip() not in path.read_bytes(), "A source file contains the full target")
    print("PASS: no individual project source contains the complete target phrase")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
