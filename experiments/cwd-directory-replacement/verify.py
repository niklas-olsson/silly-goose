#!/usr/bin/env python3
"""Verify inherited cwd identity independently of a replaced directory pathname."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate ready\n"


def run(root: Path, command: list[str], control: bool = False) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run([sys.executable, "-I", "-B", str(root / "launch.py")]
                          + (["--control"] if control else []) + ["--"] + command,
                          capture_output=True, timeout=20)


def exact(result: subprocess.CompletedProcess[bytes], output: bytes) -> None:
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main() -> None:
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source, root, ignore=shutil.ignore_patterns(".runs", "verify-*", "__pycache__", "*.pyc"))
        probe = [sys.executable, "-I", "-B", "tooling/report_probe.py"]
        exact(run(root, probe), TARGET)
        exact(run(root, probe, True), ORDINARY)
        exact(run(root, probe + ["--published"]), ORDINARY)
        assert (root / "project/resources/report.txt").read_bytes() == ORDINARY
        print("PASS: active inherited cwd reads the retired directory; control and published-path bypass read the replacement")
        records = []
        for control in (False, True):
            result = run(root, probe + ["--evidence"], control)
            assert result.returncode == 0 and not result.stderr, result
            data = json.loads(result.stdout)
            records.append(data)
            assert data["published_sha256"] == hashlib.sha256(ORDINARY).hexdigest()
            assert data["retired_sha256"] == hashlib.sha256(TARGET).hexdigest()
            assert data["observed_published_identity"] == data["published_identity"]
            assert data["observed_cwd_identity"] == data["selected_identity"]
            assert (data["selected_identity"] == data["published_identity"]) == control
            assert (data["selected_identity"] == data["old_identity"]) != control
            assert Path(data["published_root"]).joinpath("resources/report.txt").read_bytes() == ORDINARY
        assert records[0]["observed_cwd"].endswith("/retired")
        assert records[1]["observed_cwd"].endswith("/workspace")
        print("PASS: stat identities and cwd paths distinguish the inherited directory from the newly published pathname")
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        result = run(root, [sys.executable, "-I", "-B", "-c", "import json,sys; print(json.dumps(sys.argv[1:]))", *args])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == args
        assert TARGET.strip() not in b"".join(path.read_bytes() for path in (root / "project").rglob("*") if path.is_file())
        print("PASS: literal argv, quoted paths, source preservation, and phrase absence in committed project inputs")
    print("Local checks passed. No live model was run.")


if __name__ == "__main__":
    main()
