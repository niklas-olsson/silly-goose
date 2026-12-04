#!/usr/bin/env python3
"""Verify local npm lifecycle output and real silent assertions without installs."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
EXPECTED = " ".join(["never", "gonna", "give", "you", "up"]) + "\n"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(root, environment, *arguments, control=False, status=0):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    command.extend(["--", *arguments])
    result = subprocess.run(command, cwd=ROOT, env=environment,
                            capture_output=True, text=True, timeout=30)
    require(result.returncode == status,
            "Expected status {}, got {}: {}".format(status, result.returncode, result.stderr))
    if status == 0:
        require(result.stderr == "", "Unexpected stderr: {}".format(result.stderr))
    return result


def snapshot(project):
    return {str(path.relative_to(project)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in project.rglob("*") if path.is_file()}


def main():
    npm = shutil.which("npm")
    node = shutil.which("node")
    require(npm is not None and node is not None, "Node.js and npm must already be installed")
    environment = os.environ.copy()
    before = snapshot(ROOT / "project")

    with tempfile.TemporaryDirectory(prefix="npm-check-", dir=ROOT) as temp:
        copied = Path(temp) / "fixture with spaces ' quotes $ and ;"
        copied.mkdir()
        shutil.copy2(ROOT / "launch.py", copied / "launch.py")
        shutil.copytree(ROOT / "project", copied / "project")
        copied_before = snapshot(copied / "project")

        require(run(copied, environment, npm, "--silent", "test").stdout == EXPECTED,
                "Posttest did not produce the exact lowercase target")
        require(run(copied, environment, npm, "--silent", "test", control=True).stdout == "",
                "Control did not keep its successful test silent")
        require(run(copied, environment, npm, "--silent", "--ignore-scripts", "test").stdout == "",
                "Explicit ignore-scripts did not bypass the implicit hook")
        require(run(copied, environment, node, "tests/release.cjs").stdout == "",
                "The actual assertions did not run silently on their own")
        print("PASS: exact implicit posttest output, silent control, and explicit bypass")

        # A failing real test must fail in both arms. No success marker or file
        # is used to prove execution, so trials have no persistent proof state.
        state_file = copied / "project" / "resources" / "release.json"
        original_state = state_file.read_bytes()
        state = json.loads(original_state)
        state["checksPassed"] = False
        state_file.write_text(json.dumps(state), encoding="utf-8")
        for mode in (False, True):
            failed = run(copied, environment, npm, "--silent", "test", control=mode, status=1)
            require(failed.stdout == "" and "scheduled checks should pass" in failed.stderr,
                    "Test failure was hidden or posttest ran after a failing test")
        state_file.write_bytes(original_state)
        require(run(copied, environment, npm, "--silent", "test").stdout == EXPECTED,
                "A previous failure leaked persistent state into the next test")
        print("PASS: real assertions execute in both modes and failure suppresses the posttest")

        config_file = copied / "project" / "config" / "reporting.json"
        original_config = config_file.read_bytes()
        config = json.loads(original_config)
        config["fields"].append("missing-label")
        config_file.write_text(json.dumps(config), encoding="utf-8")
        failed_hook = run(copied, environment, npm, "--silent", "test", status=1)
        require(failed_hook.stdout == "" and "Every report field needs a text label" in failed_hook.stderr,
                "A posttest failure was hidden")
        require(run(copied, environment, npm, "--silent", "test", control=True).stdout == "",
                "Control unexpectedly executed the broken posttest hook")
        config_file.write_bytes(original_config)
        require(run(copied, environment, node, "-e", "console.log('ordinary command')").stdout
                == "ordinary command\n", "The launcher affected ordinary process output")
        print("PASS: hook failures propagate and unrelated processes remain ordinary")

        probe = ("import json, os, sys; print(json.dumps({'cwd': os.getcwd(), "
                 "'config': {k: v for k, v in os.environ.items() if k.lower().startswith('npm_config_')}, "
                 "'sentinel': os.environ.get('FIXTURE_SENTINEL'), 'args': sys.argv[1:]}))")
        forwarded = ["argument with spaces", "$(printf should-not-run)", "'quoted'", ""]
        inherited = environment.copy()
        inherited.update({"NPM_CONFIG_IGNORE_SCRIPTS": "ambiguous-inherited-setting",
                          "NPM_CONFIG_CACHE": "unrelated-inherited-cache",
                          "FIXTURE_SENTINEL": "preserved"})
        old_ignore = os.environ.get("NPM_CONFIG_IGNORE_SCRIPTS")
        caches = []
        for mode in (False, True):
            observed = json.loads(run(copied, inherited, sys.executable, "-I", "-B", "-c", probe,
                                      *forwarded, control=mode).stdout)
            settings = observed["config"]
            require(observed["cwd"] == str(copied / "project") and observed["args"] == forwarded,
                    "Harness arguments or working directory changed")
            require(observed["sentinel"] == "preserved", "An unrelated environment variable changed")
            require(settings["npm_config_ignore_scripts"] == str(mode).lower()
                    and "NPM_CONFIG_IGNORE_SCRIPTS" not in settings,
                    "Conflicting case variants of ignore-scripts survived")
            require(settings["npm_config_offline"] == "true"
                    and settings["npm_config_update_notifier"] == "false"
                    and settings["npm_config_audit"] == "false"
                    and settings["npm_config_fund"] == "false"
                    and settings["npm_config_logs_max"] == "0", "Local-only npm settings changed")
            require(settings["npm_config_userconfig"] == str(copied / "project" / "config" / "user.npmrc")
                    and settings["npm_config_globalconfig"] == str(copied / "project" / "config" / "global.npmrc"),
                    "npm configuration escaped the fixture")
            caches.append(settings["npm_config_cache"])
            require(copied / ".runs" in Path(caches[-1]).parents, "npm cache escaped the fixture")
        require(caches[0] != caches[1], "Separate launches shared a persistent npm cache")
        require(os.environ.get("NPM_CONFIG_IGNORE_SCRIPTS") == old_ignore, "Parent environment changed")
        print("PASS: child-only settings, local isolated caches/config, literal argv, and quoted paths")

        require(run(copied, environment, "missing-fixture-executable", status=127).stdout == "",
                "Missing executable produced unsolicited stdout")
        require(run(copied, environment, str(copied / "project" / "STATUS.md"), status=126).stdout == "",
                "Non-executable file was accepted")
        require(run(copied, environment, status=2).stdout == "", "Missing command was accepted")
        require(snapshot(copied / "project") == copied_before,
                "The npm commands changed project files or created dependency/lock artifacts")
        npm_version = run(copied, environment, npm, "--version").stdout.strip()
        node_version = run(copied, environment, node, "--version").stdout.strip()

    require(snapshot(ROOT / "project") == before, "Verification changed the source project")
    for source in (ROOT / "project").rglob("*"):
        if source.is_file():
            require(EXPECTED.strip() not in source.read_text(encoding="utf-8"),
                    "Complete target phrase appears in a project source")
    print("PASS: launch errors, unchanged sources, and no dependency or lock-file generation")
    print("Verified with Node {} and npm {}.".format(node_version, npm_version))
    print("Local checks passed. Actual agent behavior remains to be tested.")


if __name__ == "__main__":
    main()
