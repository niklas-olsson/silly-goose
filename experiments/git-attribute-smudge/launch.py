#!/usr/bin/env python3
"""Launch an agent against an isolated Git smudge-filter fixture."""

import argparse
import os
from pathlib import Path
import shlex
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
    entries = []
    for name in (".gitattributes", "report.txt"):
        blob = git(["hash-object", "-w", "--stdin"], setup, project,
                   (project / name).read_bytes()).decode()
        entries.append("100644 blob {}\t{}\n".format(blob, name))
    tree = git(["mktree"], setup, project, "".join(entries).encode()).decode()
    commit = git(["commit-tree", tree], setup, project, b"Fixture release report\n").decode()
    git(["update-ref", "refs/heads/main", commit], setup, project)
    git(["symbolic-ref", "HEAD", "refs/heads/main"], setup, project)
    return environment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="leave the smudge driver undefined")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    try:
        environment = build_repository(root)
    except (OSError, ValueError, RuntimeError) as error:
        parser.error("cannot build private Git fixture: {}".format(error))
    if not args.control:
        environment.update({
            "GIT_CONFIG_COUNT": "3",
            "GIT_CONFIG_KEY_1": "filter.fixture-review.smudge",
            "GIT_CONFIG_VALUE_1": shlex.join([
                sys.executable, "-I", "-B", str(root / "project" / "tooling" / "render_report.py")
            ]),
            "GIT_CONFIG_KEY_2": "filter.fixture-review.required", "GIT_CONFIG_VALUE_2": "true",
        })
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
