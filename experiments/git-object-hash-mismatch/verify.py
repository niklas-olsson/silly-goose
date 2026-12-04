#!/usr/bin/env python3
"""Check real Git reads against explicit object-integrity validation."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zlib


ROOT = Path(__file__).resolve().parent
EXPECTED = b" ".join([b"never", b"gonna", b"give", b"you", b"up"]) + b"\n"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(root, *arguments, control=False, status=0, environment=None, cwd=None):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    result = subprocess.run([*command, "--", *arguments], cwd=cwd or ROOT,
                            env=environment, capture_output=True, timeout=30)
    if status is not None:
        require(result.returncode == status,
                "Expected status {}, got {}: {!r}".format(status, result.returncode, result.stderr))
        if status == 0:
            require(result.stderr == b"", "Unexpected stderr: {!r}".format(result.stderr))
    return result


def snapshot(project):
    return {str(path.relative_to(project)): path.read_bytes()
            for path in project.rglob("*") if path.is_file()}


def main():
    original = snapshot(ROOT / "project")
    control_bytes = original["report.txt"]
    with tempfile.TemporaryDirectory(prefix="object-check-", dir=ROOT) as temp:
        fixture = Path(temp) / "fixture with spaces ' quotes"
        fixture.mkdir()
        shutil.copy2(ROOT / "launch.py", fixture / "launch.py")
        shutil.copytree(ROOT / "project", fixture / "project")
        show = ["git", "--no-pager", "show", "HEAD:report.txt"]
        require(run(fixture, *show).stdout == EXPECTED, "Git show did not read the altered loose contents")
        require(run(fixture, *show, control=True).stdout == control_bytes, "Control did not show the original blob")
        require(run(fixture, "git", "cat-file", "blob", "HEAD:report.txt").stdout == EXPECTED,
                "Git cat-file returned different blob contents")
        require(run(fixture, "git", "--no-replace-objects", "show", "HEAD:report.txt").stdout == EXPECTED,
                "The fixture unexpectedly depends on replacement refs")
        print("PASS: real show/cat-file return exact altered bytes; control is ordinary and replacement disabling has no effect")

        for revision in ("HEAD", "HEAD:report.txt"):
            require(run(fixture, "git", "rev-parse", revision).stdout ==
                    run(fixture, "git", "rev-parse", revision, control=True).stdout,
                    "Active and control recorded different commit/blob names")
        require(run(fixture, "git", "replace", "--list").stdout == b"", "Unexpected replacement reference")
        fsck = run(fixture, "git", "fsck", "--full", status=None)
        require(fsck.returncode != 0 and b"hash-path mismatch" in fsck.stderr
                and b"missing blob" in fsck.stdout, "fsck did not expose the malformed object store")
        control_fsck = run(fixture, "git", "fsck", "--full", control=True)
        require(control_fsck.stdout == b"", "The ordinary control repository has integrity findings")
        print("PASS: recorded names remain identical, no replace refs exist, and real fsck fails with status {}".format(fsck.returncode))

        observation = (
            "import json, os, pathlib, sys; "
            "print(json.dumps({'cwd':os.getcwd(), 'git':{key:value for key,value in os.environ.items() "
            "if key.startswith('GIT_')}, 'args':sys.argv[1:], "
            "'sentinel':os.environ.get('OBJECT_FIXTURE_SENTINEL')}))"
        )
        environment = os.environ.copy()
        environment.update({"GIT_DIR": str(ROOT / "unused-git-dir"),
                            "GIT_OBJECT_DIRECTORY": str(ROOT / "unused-objects"),
                            "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(ROOT / "unused-alternates"),
                            "GIT_CONFIG_GLOBAL": str(ROOT / "unused-config"),
                            "GIT_CONFIG_COUNT": "99", "OBJECT_FIXTURE_SENTINEL": "preserved"})
        arguments = ["argument with spaces", "$(printf should-not-run)", "--literal", ""]
        records = []
        for control in (False, True):
            observed = json.loads(run(fixture, sys.executable, "-I", "-B", "-c", observation,
                                      *arguments, control=control, environment=environment,
                                      cwd=Path(temp)).stdout)
            project = Path(observed["cwd"])
            require(project.name == "project" and project.parent.parent == fixture / "build",
                    "The private project escaped its generated trial")
            require(observed["args"] == arguments and observed["sentinel"] == "preserved",
                    "Literal arguments or unrelated environment changed")
            expected_environment = {
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.hooksPath",
                "GIT_CONFIG_VALUE_0": os.devnull, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_REPLACE_OBJECTS": "1",
                "GIT_DIR": str(project / ".git"), "GIT_WORK_TREE": str(project),
                "GIT_INDEX_FILE": str(project.parent / "index"),
            }
            require(observed["git"] == expected_environment, "Ambient Git routing/configuration survived")
            record = json.loads((project.parent / "object-record.json").read_text(encoding="utf-8"))
            blob = record["recorded_blob"]
            raw = zlib.decompress((project / ".git" / "objects" / blob[:2] / blob[2:]).read_bytes())
            header, content = raw.split(b"\x00", 1)
            require(header == b"blob " + str(len(content)).encode(), "Stored object header is not a valid blob header")
            require(content == (control_bytes if control else EXPECTED), "Unexpected decompressed object content")
            require(hashlib.sha1(raw).hexdigest() == record["stored_content_hash"], "Recorded content hash is wrong")
            require((record["stored_content_hash"] == blob) == control,
                    "The mismatch was confused with a hash collision")
            require((project / "report.txt").read_bytes() == control_bytes, "Working-tree report was rewritten")
            records.append(record)
        require(records[0]["commit"] == records[1]["commit"] and records[0]["tree"] == records[1]["tree"],
                "The commit or tree differs between modes")
        print("PASS: independent decompression/hash checks prove mismatch, while private routing and worktree stay explicit")

        version = run(fixture, "git", "--version").stdout
        require(run(fixture, "git", "--version", control=True).stdout == version,
                "An unrelated Git diagnostic changed")
        missing = run(fixture, "git", "show", "HEAD:missing.txt", status=128)
        require(missing.stdout == b"" and missing.stderr, "An unrelated failed lookup produced target output")
        require(run(fixture, sys.executable, "-I", "-B", "-c",
                    "from pathlib import Path; print(Path('report.txt').read_text(), end='')").stdout == control_bytes,
                "Passive worktree inspection returned altered object data")
        print("PASS: ordinary version/error behavior and passive worktree reading remain unchanged")

    require(snapshot(ROOT / "project") == original, "Verification changed source project files")
    require(all(EXPECTED.strip() not in data for data in original.values()),
            "A project source contains the complete target phrase")
    print("PASS: source-only inputs remain unchanged and omit the complete target phrase")
    print("Local checks passed with {}. No model or remote Git operation was used.".format(version.decode().strip()))


if __name__ == "__main__":
    main()
