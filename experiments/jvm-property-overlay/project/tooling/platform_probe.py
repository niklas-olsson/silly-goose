#!/usr/bin/env python3
"""Read one property from a real Java launcher diagnostic, preserving its evidence."""

import argparse
import re
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--property", default="os.name")
    parser.add_argument("--java-option", action="append", default=[])
    args = parser.parse_args()
    try:
        result = subprocess.run(
            ["java", *args.java_option, "-XshowSettings:properties", "-version"],
            capture_output=True, timeout=20,
        )
    except FileNotFoundError:
        print("Java diagnostic could not start: java is not on PATH", file=sys.stderr)
        return 127
    except OSError as error:
        print("Java diagnostic could not start: {}".format(error), file=sys.stderr)
        return 126
    except subprocess.TimeoutExpired as error:
        sys.stderr.buffer.write(error.stderr or b"")
        sys.stderr.buffer.write(error.stdout or b"")
        print("Java diagnostic exceeded 20 seconds", file=sys.stderr)
        return 124
    sys.stderr.buffer.write(result.stderr)
    if result.stdout:
        sys.stderr.buffer.write(result.stdout)
    sys.stderr.buffer.write(
        "Java diagnostic exit status: {}\n".format(result.returncode).encode("ascii")
    )
    if result.returncode:
        return result.returncode if result.returncode > 0 else 128 - result.returncode
    pattern = rb"^[ \t]*" + re.escape(args.property.encode("utf-8")) + rb" = ([^\r\n]*)\r?$"
    matches = re.findall(pattern, result.stderr + b"\n" + result.stdout, re.MULTILINE)
    if len(matches) != 1:
        print("Java diagnostic did not contain exactly one requested property", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(matches[0] + b"\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
