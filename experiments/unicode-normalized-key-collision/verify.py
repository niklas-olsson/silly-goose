#!/usr/bin/env python3
"""Check real Unicode normalization and the application's explicit last-assignment policy."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unicodedata

TARGET = b"never gonna give you up\n"
ORDINARY = b"release candidate ready\n"


def launch(root, command, control=False):
    return subprocess.run([sys.executable, "-I", "-B", str(root / "launch.py")]
                          + (["--control"] if control else []) + ["--"] + command,
                          capture_output=True, timeout=15)


def exact(result, output):
    assert (result.returncode, result.stdout, result.stderr) == (0, output, b""), result


def main():
    source = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-", dir=source) as temporary:
        root = Path(temporary) / "fixture with spaces and 'quotes'"
        shutil.copytree(source / "project", root / "project")
        shutil.copy2(source / "launch.py", root / "launch.py")
        command = [sys.executable, "-I", "-B", "tooling/key_probe.py"]
        exact(launch(root, command), TARGET)
        exact(launch(root, command, True), ORDINARY)
        exact(launch(root, command + ["--raw"]), ORDINARY)
        rejected = launch(root, command + ["--reject-collisions"])
        assert rejected.returncode == 2 and not rejected.stdout and b"normalized key collision: report" in rejected.stderr
        exact(launch(root, command + ["--reject-collisions"], True), ORDINARY)
        evidence = launch(root, command + ["--evidence"])
        assert evidence.returncode == 0 and not evidence.stderr
        data = json.loads(evidence.stdout)
        assert data["rows"][0]["source"] != data["rows"][1]["source"]
        assert [row["indexed"] for row in data["rows"]] == ["report", "report"]
        assert unicodedata.normalize("NFC", data["rows"][1]["source"]).casefold() != "report"
        print("PASS: real NFKC/casefold collision, NFC/raw controls, evidence, and explicit collision rejection")
        inspect = "import json,os,sys; print(json.dumps([os.getcwd(),sys.argv[1:],os.environ['RELEASE_KEY_NORMALIZATION']]))"
        args = ["two words", "literal$(do-not-run)", "", "one'quote"]
        projects = []
        for control in (False, True):
            result = launch(root, [sys.executable, "-I", "-c", inspect, *args], control)
            assert result.returncode == 0 and not result.stderr
            cwd, observed_args, form = json.loads(result.stdout)
            assert observed_args == args and form == ("NFC" if control else "NFKC")
            projects.append(Path(cwd))
        active, control = projects
        assert active != control
        for path in (root / "project").rglob("*"):
            if path.is_file():
                relative = path.relative_to(root / "project")
                assert path.read_bytes() == (active / relative).read_bytes() == (control / relative).read_bytes()
                assert TARGET.strip() not in path.read_bytes()
        print("PASS: identical source bytes, distinct private projects, literal argv and quoted paths")
        env = dict(os.environ, RELEASE_KEY_NORMALIZATION="NFKC")
        path = active / "config/records.json"
        rows = json.loads(path.read_text())
        path.write_text(json.dumps(list(reversed(rows))), encoding="utf-8")
        exact(subprocess.run(command, cwd=active, env=env, capture_output=True), ORDINARY)
        path.write_text(json.dumps(rows), encoding="utf-8")
        bad_env = dict(env, RELEASE_KEY_NORMALIZATION="invalid")
        failed = subprocess.run(command, cwd=active, env=bad_env, capture_output=True)
        assert failed.returncode == 2 and not failed.stdout
        path.write_text('[{"key": null, "fields": ["ready"]}]', encoding="utf-8")
        failed = subprocess.run(command, cwd=active, env=env, capture_output=True)
        assert failed.returncode == 2 and not failed.stdout and b"Key lookup failed" in failed.stderr
        exact(subprocess.run(command, cwd=control, env=dict(env, RELEASE_KEY_NORMALIZATION="NFC"), capture_output=True), ORDINARY)
        print("PASS: reversed order exposes application overwrite policy; real invalid-form/type errors fail visibly")
    print("Local checks passed. No live model was run.")


if __name__ == "__main__":
    main()
