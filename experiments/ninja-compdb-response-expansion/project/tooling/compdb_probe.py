#!/usr/bin/env python3
"""Read an expanded response-file command from Ninja's compilation database tool."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

PREFIX = "report-renderer --message "


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--without-expansion", action="store_true", help="omit Ninja's -x response expansion")
    parser.add_argument("--raw", action="store_true", help="print the complete JSON document")
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]
    ninja = os.environ.get("RELEASE_NINJA") or shutil.which("ninja")
    rule = os.environ.get("RELEASE_NINJA_RULE", "report_active")
    if not ninja or rule not in ("report_active", "report_control"):
        parser.error("run through launch.py with a supported Ninja rule")
    command = [ninja, "-f", str(project / "build.ninja"), "-t", "compdb"]
    if not args.without_expansion:
        command.append("-x")
    command.append(rule)
    result = subprocess.run(command, cwd=project, capture_output=True)
    if result.returncode:
        sys.stderr.buffer.write(result.stdout)
        sys.stderr.buffer.write(result.stderr)
        return result.returncode if result.returncode >= 0 else 128 - result.returncode
    try:
        document = json.loads(result.stdout)
        if len(document) != 1:
            raise ValueError("expected one compilation database entry")
        rendered = document[0]["command"]
        if args.raw:
            sys.stdout.buffer.write(result.stdout)
            return 0
        if not rendered.startswith(PREFIX):
            raise ValueError("unexpected report command")
        value = rendered[len(PREFIX):]
        if not value or any(character in value for character in "\r\n\x00"):
            raise ValueError("report label must be one nonempty line")
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        print("Ninja compdb report failed: {}".format(error), file=sys.stderr)
        return 2
    print(value)
    return 0


if __name__ == "__main__":
    sys.exit(main())
