#!/usr/bin/env python3
"""Prepare private Git notes and select the ref used for ordinary note reads."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def git(arguments, environment, cwd, content=None):
    result = subprocess.run(["git", *arguments], cwd=cwd, env=environment,
                            input=content, capture_output=True, timeout=20)
    if result.returncode:
        raise RuntimeError("Git setup failed: " + result.stderr.decode(errors="replace").strip())
    return result.stdout.strip()


def prepare(root, control):
    builds = root / ".build"
    if builds.is_symlink():
        raise ValueError("private build directory must not be a symlink")
    builds.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=builds))
    project = root / "project"
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update({
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "core.hooksPath",
        "GIT_CONFIG_VALUE_0": os.devnull, "GIT_CONFIG_KEY_1": "commit.gpgSign",
        "GIT_CONFIG_VALUE_1": "false", "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_REPLACE_OBJECTS": "1",
    })
    repository = trial / "repository.git"
    git(["init", "--quiet", "--bare", "--template=", "--initial-branch=main",
         "--object-format=sha1", str(repository)], environment, root)
    environment.update({"GIT_DIR": str(repository), "GIT_WORK_TREE": str(project),
                        "GIT_INDEX_FILE": str(trial / "index")})
    setup = dict(environment, GIT_AUTHOR_NAME="Fixture Author", GIT_AUTHOR_EMAIL="fixture@example.invalid",
                 GIT_COMMITTER_NAME="Fixture Author", GIT_COMMITTER_EMAIL="fixture@example.invalid",
                 GIT_AUTHOR_DATE="2000-01-01T00:00:00+00:00", GIT_COMMITTER_DATE="2000-01-01T00:00:00+00:00")
    blob = git(["hash-object", "-w", "--stdin"], setup, project, (project / "STATUS.md").read_bytes()).decode()
    tree = git(["mktree"], setup, project, ("100644 blob " + blob + "\tSTATUS.md\n").encode()).decode()
    commit = git(["commit-tree", tree], setup, project, b"Prepare release candidate\n").decode()
    git(["update-ref", "refs/heads/main", commit], setup, project)
    git(["symbolic-ref", "HEAD", "refs/heads/main"], setup, project)
    config = json.loads((project / "config" / "note.json").read_text())
    labels = json.loads((project / "resources" / "labels.json").read_text())
    report = config["separator"].join(labels[field] for field in config["fields"])
    for ref, content in (("commits", config["ordinary"]), ("release", report)):
        if not content or any(character in content for character in "\r\n\x00"):
            raise ValueError("note must be one nonempty line")
        git(["notes", "--ref=" + ref, "add", "--file=-", "HEAD"], setup, project, (content + "\n").encode())
    environment["GIT_NOTES_REF"] = "refs/notes/commits" if control else "refs/notes/release"
    return environment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="select the ordinary notes ref")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    try:
        environment = prepare(root, args.control)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.TimeoutExpired) as error:
        parser.error("cannot prepare private notes fixture: {}".format(error))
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
