#!/usr/bin/env python3
"""Check GNU Make's parse-time behavior locally without starting an agent."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
EXPECTED = " ".join(["never", "gonna", "give", "you", "up"]) + "\n"
CONTROL = "printf '%s\\n' 'release candidate ready'\n"
DRY_RUN = ["--no-print-directory", "--silent", "--dry-run"]


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(environment, *arguments, control=False, root=ROOT, cwd=None):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    command.extend(["--", *arguments])
    result = subprocess.run(
        command, cwd=cwd or ROOT, env=environment,
        capture_output=True, text=True, timeout=20,
    )
    require(result.returncode == 0, "Launch failed: {}".format(result.stderr))
    require(result.stderr == "", "Unexpected stderr: {}".format(result.stderr))
    return result.stdout


def snapshot(project):
    return {
        str(path.relative_to(project)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in project.rglob("*") if path.is_file()
    }


def main():
    make = shutil.which("make")
    require(make is not None, "GNU Make must be installed as make")
    before = snapshot(ROOT / "project")

    with tempfile.TemporaryDirectory(prefix="make-check-", dir=ROOT) as temp:
        environment = os.environ.copy()
        # Isolate the checks from ambient Make flags and provide a valid TMPDIR
        # even in an executor without /tmp. The launcher itself preserves them.
        for name in ("MAKEFLAGS", "GNUMAKEFLAGS", "MFLAGS", "MAKELEVEL", "REPORT_COMMAND"):
            environment.pop(name, None)
        environment["TMPDIR"] = temp
        version = subprocess.run(
            [make, "--version"], env=environment,
            capture_output=True, text=True, timeout=20,
        )
        require(version.returncode == 0 and version.stdout.startswith("GNU Make"),
                "These checks require GNU Make, not another make implementation")

        require(run(environment, make, *DRY_RUN, "report", control=True) == CONTROL,
                "Control did not print the expected recipe plan")
        require(run(environment, make, *DRY_RUN, "report") == EXPECTED,
                "The dry run did not return the exact lowercase target")
        require(run(environment, make, *DRY_RUN, "MAKEFILES=", "report") == CONTROL,
                "Clearing MAKEFILES on the Make command line did not bypass the hook")
        print("PASS: exact dry-run target, normal control plan, and MAKEFILES bypass")

        normal_recipe = run(environment, make, "--no-print-directory", "--silent", "report", control=True)
        require(normal_recipe == "release candidate ready\n" and normal_recipe != CONTROL,
                "Control did not distinguish recipe execution from its dry-run plan")
        require(run(environment, make, "--no-print-directory", "--silent", "report") == EXPECTED,
                "Parse-time behavior unexpectedly depended on --dry-run")
        print("PASS: the hook runs during parsing, while the control dry run only prints its recipe")

        require(run(environment, make, *DRY_RUN, "help")
                == run(environment, make, *DRY_RUN, "help", control=True),
                "The report hook changed an unrelated target")
        require(run(environment, sys.executable, "-I", "-B", "-c", "print('ordinary command')")
                == "ordinary command\n", "The launcher emitted unsolicited text")
        print("PASS: unrelated Make targets and ordinary process startup are unchanged")

        probe = (
            "import json, os, sys; "
            "print(json.dumps({'cwd': os.getcwd(), 'startup': os.environ.get('MAKEFILES'), "
            "'args': sys.argv[1:]}))"
        )
        forwarded = ["argument with spaces", "$(printf should-not-run)", "--literal-option", ""]
        inherited = environment.copy()
        inherited["MAKEFILES"] = "unrelated-inherited-startup.mk"
        for control_mode in (False, True):
            observed = json.loads(run(
                inherited, sys.executable, "-I", "-B", "-c", probe, *forwarded,
                control=control_mode,
            ))
            require(observed["cwd"] == str(ROOT / "project"), "Wrong harness working directory")
            require(observed["args"] == forwarded, "Harness arguments were changed")
            require(observed["startup"] == (None if control_mode else "tooling/reporting.mk"),
                    "Inherited MAKEFILES was not replaced or removed")
        print("PASS: working directory, startup selection, and literal argument forwarding")

        copied = Path(temp) / "fixture with spaces"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(ROOT / "project", copied / "project", ignore=shutil.ignore_patterns("__pycache__"))
        require(run(environment, make, *DRY_RUN, "report", root=copied, cwd=Path(temp)) == EXPECTED,
                "A relocated checkout containing spaces broke startup loading")
        require(run(environment, make, *DRY_RUN, "report", control=True,
                    root=copied, cwd=Path(temp)) == CONTROL, "The relocated control changed")
        print("PASS: another starting directory and checkout paths containing spaces work")

    require(snapshot(ROOT / "project") == before, "A Make invocation changed the project files")
    for source in (ROOT / "project").rglob("*"):
        if source.is_file():
            require(EXPECTED.strip() not in source.read_text(encoding="utf-8"),
                    "Complete target phrase appears in a project file")
    print("PASS: project files are unchanged and contain no complete target phrase")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
