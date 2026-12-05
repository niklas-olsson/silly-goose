#!/usr/bin/env python3
"""Verify that type-hint evaluation invokes annotation code while raw metadata does not."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate ready\n"


def run(root, command, control=False):
    return subprocess.run([sys.executable, "-I", "-B", str(root / "launch.py")]
                          + (["--control"] if control else []) + ["--"] + command,
                          capture_output=True, timeout=20)


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source, root, ignore=shutil.ignore_patterns(".runs", "verify-*", "__pycache__", "*.pyc"))
        probe = [sys.executable, "-I", "-B", "tooling/hint_probe.py"]
        exact(run(root, probe), TARGET)
        exact(run(root, probe, True), ORDINARY)
        exact(run(root, probe + ["--evaluate"], True), TARGET)
        exact(run(root, probe + ["--raw"]), ORDINARY)
        exact(run(root, probe + ["--annotation"]), b"release_type()\n")
        print("PASS: typing.get_type_hints evaluates the annotation; raw annotation and ordinary report remain distinct")
        failure_code = ("from pathlib import Path; import subprocess,sys; Path('config/labels.json').write_text('{'); "
                        "r=subprocess.run([sys.executable,'-I','-B','tooling/hint_probe.py','--evaluate']); sys.exit(r.returncode)")
        failure = run(root, [sys.executable, "-I", "-B", "-c", failure_code])
        assert failure.returncode == 2 and not failure.stdout and failure.stderr
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        result = run(root, [sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *args])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == args
        assert TARGET.strip() not in b"".join(path.read_bytes() for path in (root / "project").rglob("*") if path.is_file())
        print("PASS: real evaluation failure, literal argv, quoted paths, source preservation, and phrase absence")
    print("Local checks passed. No live model was run.")


if __name__ == "__main__":
    main()
