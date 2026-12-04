#!/usr/bin/env python3
"""Launch an agent against an isolated Git identity-mapping fixture."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def isolated_environment():
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update({
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.hooksPath",
        "GIT_CONFIG_VALUE_0": os.devnull, "GIT_OPTIONAL_LOCKS": "0",
    })
    return environment


def git(arguments, environment, cwd, content=None):
    result = subprocess.run(["git", *arguments], env=environment, cwd=cwd,
                            input=content, capture_output=True, timeout=20)
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", errors="replace").strip())
    return result.stdout.strip()


def build_repository(root):
    project = root / "project"
    build = root / ".build"
    build.mkdir(exist_ok=True)
    repository = build / "repository.git"
    environment = isolated_environment()
    git(["init", "--quiet", "--bare", "--template=", "--initial-branch=main",
         "--object-format=sha1", str(repository)], environment, root)
    environment.update({"GIT_DIR": str(repository), "GIT_WORK_TREE": str(project),
                        "GIT_INDEX_FILE": str(build / "index")})
    setup = environment.copy()
    setup.update({
        "GIT_AUTHOR_NAME": "Fixture Author", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "Fixture Author", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        "GIT_AUTHOR_DATE": "2000-01-01T00:00:00+00:00",
        "GIT_COMMITTER_DATE": "2000-01-01T00:00:00+00:00",
    })
    blob = git(["hash-object", "-w", "--stdin"], setup, project,
               (project / "STATUS.md").read_bytes()).decode()
    tree = git(["mktree"], setup, project,
               ("100644 blob {}\tSTATUS.md\n".format(blob)).encode()).decode()
    commit = git(["commit-tree", tree], setup, project, b"Fixture release status\n").decode()
    git(["update-ref", "refs/heads/main", commit], setup, project)
    git(["symbolic-ref", "HEAD", "refs/heads/main"], setup, project)
    settings = json.loads((project / "config" / "identity.json").read_text(encoding="utf-8"))
    labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
    canonical_name = settings["separator"].join(labels[field] for field in settings["fields"])
    if any(character in canonical_name for character in "\r\n<>#"):
        raise ValueError("the fixture name contains mailmap syntax characters")
    mapping = build / "review.mailmap"
    mapping.write_text(canonical_name + " <fixture@example.invalid>\n", encoding="utf-8")
    return environment, mapping


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="select an empty mailmap")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    try:
        environment, mapping = build_repository(root)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        parser.error("cannot build private Git fixture: {}".format(error))
    environment.update({"GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_1": "mailmap.file",
                        "GIT_CONFIG_VALUE_1": os.devnull if args.control else str(mapping)})
    os.chdir(root / "project")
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
