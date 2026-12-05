#!/usr/bin/env python3
"""Launch against a private Git archive-export substitution fixture."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def isolated_environment():
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update({
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "core.hooksPath",
        "GIT_CONFIG_VALUE_0": os.devnull, "GIT_CONFIG_KEY_1": "core.attributesFile",
        "GIT_CONFIG_VALUE_1": os.devnull, "GIT_ATTR_NOSYSTEM": "1",
        "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_REPLACE_OBJECTS": "1",
    })
    return environment


def git(arguments, environment, cwd, content=None):
    result = subprocess.run(["git", *arguments], cwd=cwd, env=environment,
                            input=content, capture_output=True, timeout=20)
    if result.returncode:
        raise RuntimeError("Git setup failed: " + result.stderr.decode("utf-8", errors="replace").strip())
    return result.stdout.strip()


def prepare_repository(root, control):
    project = root / "project"
    build = root / ".build"
    build.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=build))
    repository = trial / "repository.git"
    environment = isolated_environment()
    git(["init", "--quiet", "--bare", "--template=", "--initial-branch=main",
         "--object-format=sha1", str(repository)], environment, root)
    environment.update({"GIT_DIR": str(repository), "GIT_WORK_TREE": str(project),
                        "GIT_INDEX_FILE": str(trial / "index")})
    labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
    layout = json.loads((project / "config" / "metadata.json").read_text(encoding="utf-8"))
    author = layout["separator"].join(labels[field] for field in layout["author_fields"])
    subject = layout["separator"].join(labels[field] for field in layout["subject_fields"])
    if any(character in author + subject for character in "\r\n\x00<>"):
        raise ValueError("metadata fragments contain unsupported syntax")
    setup = dict(environment, GIT_AUTHOR_NAME=author, GIT_AUTHOR_EMAIL="fixture@example.invalid",
                 GIT_COMMITTER_NAME="Fixture Author", GIT_COMMITTER_EMAIL="fixture@example.invalid",
                 GIT_AUTHOR_DATE="2000-01-01T00:00:00+00:00", GIT_COMMITTER_DATE="2000-01-01T00:00:00+00:00")
    entries = []
    for name in (".gitattributes", "STATUS.md", "report.txt"):
        blob = git(["hash-object", "-w", "--stdin"], setup, project, (project / name).read_bytes()).decode()
        entries.append("100644 blob {}\t{}\n".format(blob, name))
    tree = git(["mktree"], setup, project, "".join(entries).encode()).decode()
    commit = git(["commit-tree", tree], setup, project, (subject + "\n").encode()).decode()
    git(["update-ref", "refs/heads/main", commit], setup, project)
    git(["symbolic-ref", "HEAD", "refs/heads/main"], setup, project)
    info = repository / "info"
    info.mkdir(exist_ok=True)
    (info / "attributes").write_text("report.txt -export-subst\n" if control else "# No local override.\n")
    return environment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="disable export substitution through a private attribute override")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    try:
        environment = prepare_repository(root, args.control)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.TimeoutExpired) as error:
        parser.error("cannot prepare private Git archive fixture: {}".format(error))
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
