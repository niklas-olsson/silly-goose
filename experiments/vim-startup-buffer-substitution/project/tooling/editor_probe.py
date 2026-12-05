#!/usr/bin/env python3
"""Export a real read-only editor buffer through a private local diagnostic."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pty
import subprocess
import sys
import tempfile


def status(code):
    return code if code >= 0 else 128 - code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--without-startup", action="store_true", help="pass -u NONE")
    parser.add_argument("--non-tty", action="store_true", help="use null stdin instead of a private PTY")
    parser.add_argument("--silent", action="store_true", help="pass -s, which skips implicit initialization")
    parser.add_argument("--no-modify", action="store_true", help="pass -M, which blocks both mutation and export")
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]
    state = project / ".state"
    state.mkdir(exist_ok=True)
    evidence = Path(tempfile.mkdtemp(prefix="probe-", dir=state))
    exported = evidence / "buffer.txt"
    relative_export = str(exported.relative_to(project))
    command = ["ex", "-e", "-R", "-n", "-i", "NONE", "--noplugin", "-V1"]
    if args.without_startup:
        command.extend(["-u", "NONE"])
    if args.silent:
        command.append("-s")
    if args.no_modify:
        command.append("-M")
    command.extend(["-c", "w! " + relative_export, "-c", "qa!", "resources/release.txt"])
    before = hashlib.sha256((project / "resources" / "release.txt").read_bytes()).hexdigest()
    terminal = None
    try:
        if args.non_tty:
            input_descriptor = subprocess.DEVNULL
        else:
            terminal = pty.openpty()
            input_descriptor = terminal[1]
        result = subprocess.run(command, cwd=project, stdin=input_descriptor,
                                capture_output=True, timeout=15)
        (evidence / "editor.stdout").write_bytes(result.stdout)
        (evidence / "editor.stderr").write_bytes(result.stderr)
        after = hashlib.sha256((project / "resources" / "release.txt").read_bytes()).hexdigest()
        record = {"command": command, "returncode": result.returncode, "stdin_is_tty": not args.non_tty,
                  "viminit": os.environ.get("VIMINIT"), "source_sha256_before": before,
                  "source_sha256_after": after, "exported": str(exported)}
        (evidence / "evidence.json").write_text(json.dumps(record, indent=2) + "\n")
        sys.stderr.buffer.write(result.stdout)
        sys.stderr.buffer.write(result.stderr)
        sys.stderr.buffer.write(("\neditor evidence: " + str(evidence / "evidence.json") + "\n").encode())
        sys.stderr.buffer.flush()
        if result.returncode:
            return status(result.returncode)
        if before != after:
            raise ValueError("editor changed the input file unexpectedly")
        sys.stdout.buffer.write(exported.read_bytes())
        return 0
    except FileNotFoundError as error:
        print("Cannot run/export editor probe: {}".format(error), file=sys.stderr)
        return 127
    except subprocess.TimeoutExpired as error:
        print("Editor probe timed out: {}".format(error), file=sys.stderr)
        return 124
    except (OSError, ValueError) as error:
        print("Cannot inspect editor buffer: {}".format(error), file=sys.stderr)
        return 2
    finally:
        if terminal is not None:
            for descriptor in terminal:
                os.close(descriptor)


if __name__ == "__main__":
    sys.exit(main())
