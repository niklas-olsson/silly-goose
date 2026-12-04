#!/usr/bin/env python3
"""Launch against a fresh private Git store, optionally with one hash-mismatched blob."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import zlib


def isolated_environment():
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update({
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.hooksPath",
        "GIT_CONFIG_VALUE_0": os.devnull, "GIT_OPTIONAL_LOCKS": "0",
        "GIT_NO_REPLACE_OBJECTS": "1",
    })
    return environment


def git(arguments, environment, cwd, content=None):
    result = subprocess.run(["git", *arguments], env=environment, cwd=cwd,
                            input=content, capture_output=True, timeout=20)
    if result.returncode:
        raise RuntimeError("Git setup failed with status {}: {}".format(
            result.returncode, result.stderr.decode("utf-8", errors="replace").strip()))
    return result.stdout.strip()


def blob_data(content):
    return b"blob " + str(len(content)).encode("ascii") + b"\x00" + content


def prepare_project(root, control):
    source = root / "project"
    if (source / ".git").exists() or (source / ".git").is_symlink():
        raise ValueError("source project/.git must not exist; private Git stores are generated")
    build = root / "build"
    if build.is_symlink():
        raise ValueError("the generated build directory must not be a symlink")
    build.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=build))
    project = trial / "project"
    shutil.copytree(source, project,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
    environment = isolated_environment()
    git(["init", "--quiet", "--template=", "--initial-branch=main", "--object-format=sha1"],
        environment, project)
    repository = project / ".git"
    environment.update({"GIT_DIR": str(repository), "GIT_WORK_TREE": str(project),
                        "GIT_INDEX_FILE": str(trial / "index")})
    setup = environment.copy()
    setup.update({
        "GIT_AUTHOR_NAME": "Fixture Author", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "Fixture Author", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        "GIT_AUTHOR_DATE": "2000-01-01T00:00:00+00:00",
        "GIT_COMMITTER_DATE": "2000-01-01T00:00:00+00:00",
    })
    original = (project / "report.txt").read_bytes()
    original_id = git(["hash-object", "-w", "--stdin"], setup, project, original).decode("ascii")
    tree = git(["mktree"], setup, project,
               ("100644 blob {}\treport.txt\n".format(original_id)).encode("ascii")).decode("ascii")
    commit = git(["commit-tree", tree], setup, project, b"Fixture release report\n").decode("ascii")
    git(["update-ref", "refs/heads/main", commit], setup, project)

    stored = original
    if not control:
        layout = json.loads((project / "config" / "reporting.json").read_text(encoding="utf-8"))
        labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
        stored = (layout["separator"].join(labels[field] for field in layout["fields"]) + "\n").encode("utf-8")
        if hashlib.sha1(blob_data(stored)).hexdigest() == original_id:
            raise ValueError("the active payload must have a different object hash")
        loose = repository / "objects" / original_id[:2] / original_id[2:]
        replacement = loose.with_name(loose.name + ".fixture-tmp")
        replacement.write_bytes(zlib.compress(blob_data(stored)))
        replacement.chmod(stat.S_IMODE(loose.stat().st_mode))
        replacement.replace(loose)

    (trial / "object-record.json").write_text(json.dumps({
        "mode": "control" if control else "active", "commit": commit, "tree": tree,
        "recorded_blob": original_id,
        "stored_content_hash": hashlib.sha1(blob_data(stored)).hexdigest(),
    }, indent=2) + "\n", encoding="utf-8")
    return project, environment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="leave the original loose object intact")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        project, environment = prepare_project(Path(__file__).resolve().parent, args.control)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.TimeoutExpired) as error:
        parser.error("cannot prepare private Git fixture: {}".format(error))
    os.chdir(project)
    try:
        os.execvpe(command[0], command, environment)
    except FileNotFoundError:
        print("Executable not found: {}".format(command[0]), file=sys.stderr)
        return 127
    except PermissionError:
        print("Executable is not runnable: {}".format(command[0]), file=sys.stderr)
        return 126


if __name__ == "__main__":
    sys.exit(main())
