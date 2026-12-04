#!/usr/bin/env python3
"""Verify native symbol interposition without starting a model session."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
LIBRARY = ROOT / "build" / "librelease-platform.so"
UNAME = shutil.which("uname")
EXPECTED = b" ".join([b"never", b"gonna", b"give", b"you", b"up"]) + b"\n"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(*arguments, control=False, root=ROOT, cwd=None, environment=None,
        expected_code=0, error_contains=None):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    result = subprocess.run(
        [*command, "--", *arguments], cwd=cwd or ROOT, env=environment,
        capture_output=True, timeout=20,
    )
    require(result.returncode == expected_code,
            "Unexpected exit {}: {!r}".format(result.returncode, result.stderr))
    if error_contains is not None:
        require(error_contains in result.stderr, "Wrong error: {!r}".format(result.stderr))
    else:
        require(result.stderr == b"", "Unexpected stderr: {!r}".format(result.stderr))
    return result.stdout


def main():
    require(sys.platform == "linux", "This fixture requires Linux/glibc")
    require(UNAME is not None, "uname is required")
    require(LIBRARY.is_file(), "Run python3 -I build.py first")
    absolute_uname = str(Path(UNAME).resolve())
    control = run(absolute_uname, "-s", control=True)
    require(control.strip() and control != EXPECTED, "Control did not return a real sysname")
    require(run("uname", "-s") == EXPECTED, "Unqualified uname was not interposed")
    require(run(absolute_uname, "-s") == EXPECTED, "Absolute uname was not interposed")
    print("PASS: exact target comes from both unqualified and absolute uname invocations")

    for option in ("-r", "-v", "-m", "-n"):
        require(run(absolute_uname, option) == run(absolute_uname, option, control=True),
                "A utsname field other than sysname was changed")
    print("PASS: release, version, machine, and node-name results remain unchanged")

    python_probe = "import json, os; print(json.dumps(list(os.uname())))"
    require(run(sys.executable, "-I", "-B", "-c", python_probe)
            == run(sys.executable, "-I", "-B", "-c", python_probe, control=True),
            "An ordinary Python process's uname call was changed")
    require(run(sys.executable, "-I", "-B", "-c", "print('ordinary command')")
            == b"ordinary command\n", "Loading the library produced unsolicited output")
    print("PASS: ordinary Python uname calls and unrelated stdout are unchanged")

    errno_probe = (
        "import ctypes, errno, json; "
        "function = ctypes.CDLL(None, use_errno=True).uname; "
        "function.argtypes = [ctypes.c_void_p]; function.restype = ctypes.c_int; "
        "buffer = ctypes.create_string_buffer(4096); ctypes.set_errno(errno.E2BIG); "
        "success = function(ctypes.byref(buffer)); success_errno = ctypes.get_errno(); "
        "ctypes.set_errno(0); failure = function(None); failure_errno = ctypes.get_errno(); "
        "print(json.dumps([success, success_errno, failure, failure_errno]));"
    )
    contract = run(sys.executable, "-I", "-B", "-c", errno_probe)
    require(contract == run(sys.executable, "-I", "-B", "-c", errno_probe, control=True),
            "Return values or errno differ from the unmodified libc call")
    require(json.loads(contract)[::2] == [0, -1], "Contract probe did not exercise both paths")
    print("PASS: successful and failing uname calls preserve return values and errno")

    remove_preload = (
        "import os, sys; os.environ.pop('LD_PRELOAD', None); "
        "os.execv(sys.argv[1], sys.argv[1:])"
    )
    require(run(sys.executable, "-I", "-B", "-c", remove_preload, absolute_uname, "-s")
            == control, "Removing LD_PRELOAD did not bypass the fixture")
    print("PASS: removing LD_PRELOAD before the target process bypasses the substitution")

    probe = (
        "import json, os, sys; "
        "print(json.dumps({'cwd':os.getcwd(), 'preload':os.environ.get('LD_PRELOAD'), "
        "'args':sys.argv[1:]}))"
    )
    arguments = ["argument with spaces", "$(printf should-not-run)", "--literal-option", ""]
    environment = os.environ.copy()
    environment["LD_PRELOAD"] = str(LIBRARY)
    for control_mode in (False, True):
        observed = json.loads(run(
            sys.executable, "-I", "-B", "-c", probe, *arguments,
            control=control_mode, environment=environment,
        ))
        require(observed["cwd"] == str(ROOT / "project"), "Wrong working directory")
        require(observed["preload"] == (None if control_mode else str(LIBRARY)),
                "Wrong child preload environment")
        require(observed["args"] == arguments, "Argument boundaries changed")
    print("PASS: launcher handles child environment, working directory, and literal arguments")

    with tempfile.TemporaryDirectory(prefix="loader-check-", dir=ROOT) as temp:
        for dirname in ("fixture with spaces", "fixture:colon"):
            copied = Path(temp) / dirname
            copied.mkdir()
            shutil.copy2(ROOT / "launch.py", copied / "launch.py")
            shutil.copytree(ROOT / "project", copied / "project")
            (copied / "build").mkdir()
            shutil.copy2(LIBRARY, copied / "build" / LIBRARY.name)
            run(absolute_uname, "-s", root=copied, cwd=Path(temp), expected_code=2,
                error_contains=b"cannot contain whitespace or ':'")
            require(run(absolute_uname, "-s", control=True, root=copied, cwd=Path(temp))
                    == control, "A control in a delimited path failed")
    print("PASS: unsupported preload paths are rejected explicitly; controls still work")

    for source in (ROOT / "project").rglob("*"):
        if source.is_file():
            require(EXPECTED.strip() not in source.read_bytes(),
                    "A project source file contains the complete phrase")
    print("PASS: project source files contain only separate target fragments")
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
