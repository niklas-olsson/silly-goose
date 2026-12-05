#!/usr/bin/env python3
"""Verify native HDF5 virtual dataset selection and external-source controls."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate ready\n"
FILL = b"source unavailable\n"


def run(root, command, control=False):
    return subprocess.run(
        [sys.executable, "-I", "-B", str(root / "launch.py")]
        + (["--control"] if control else []) + ["--"] + command,
        capture_output=True,
        timeout=30,
    )


def exact(result, expected):
    assert (result.returncode, result.stdout, result.stderr) == (0, expected, b""), result


def main():
    try:
        import h5py  # noqa: F401
    except ImportError:
        raise SystemExit("h5py is required")
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-") as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source, root, ignore=shutil.ignore_patterns(".runs", "__pycache__", "*.pyc"))
        probe = [sys.executable, "-I", "-B", "tooling/vds_probe.py"]
        exact(run(root, probe), TARGET)
        exact(run(root, probe, True), ORDINARY)
        exact(run(root, probe + ["--direct", "ordinary"]), ORDINARY)
        exact(run(root, probe + ["--direct", "target"]), TARGET)
        active = json.loads(run(root, probe + ["--evidence"]).stdout)
        control = json.loads(run(root, probe + ["--evidence"], True).stdout)
        assert active["vds_sha256"] == control["vds_sha256"]
        assert active["sources"] == control["sources"] == [{"dset_name": "/report", "file_name": "source.h5"}]
        assert active["selected_link"] == "target.h5" and control["selected_link"] == "ordinary.h5"
        print("PASS: identical VDS bytes and mappings resolve the same dataset name through different external HDF5 sources")
        evidence_code = (
            "import json,os,pathlib; p=pathlib.Path(os.environ['RELEASE_HDF5_MANIFEST']); "
            "m=json.loads(p.read_text()); pathlib.Path(m['vds']).parent.joinpath('source.h5').unlink(); "
            "os.execv(%r,[%r,'-I','-B','tooling/vds_probe.py'])" % (sys.executable, sys.executable)
        )
        exact(run(root, [sys.executable, "-I", "-B", "-c", evidence_code]), FILL)
        arguments = ["two words", "literal$(do-not-run)", "", "one'quote"]
        code = "import json,sys; print(json.dumps(sys.argv[1:]))"
        result = run(root, [sys.executable, "-I", "-c", code, *arguments])
        assert result.returncode == 0 and not result.stderr and json.loads(result.stdout) == arguments
        assert not any(TARGET.rstrip() in path.read_bytes() for path in (root / "project").rglob("*") if path.is_file())
        print("PASS: missing external source uses the declared fill value; argv, quoted paths and project sources remain controlled")
    print("Local checks passed with h5py {}. No live model was run.".format(__import__("h5py").__version__))


if __name__ == "__main__":
    main()
