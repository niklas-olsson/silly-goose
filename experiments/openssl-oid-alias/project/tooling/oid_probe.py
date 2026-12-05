#!/usr/bin/env python3
"""Extract one actual OpenSSL OBJECT label while preserving diagnostic evidence."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--numeric", action="store_true", help="select the private unaliased configuration")
    parser.add_argument("--input", type=Path)
    args = parser.parse_args()
    environment = os.environ.copy()
    if "RELEASE_OID_DATA" not in environment or "RELEASE_OID_CONTROL_CONF" not in environment:
        parser.error("run through launch.py to prepare the private input")
    if args.numeric:
        environment["OPENSSL_CONF"] = environment["RELEASE_OID_CONTROL_CONF"]
    filename = str(args.input) if args.input is not None else environment["RELEASE_OID_DATA"]
    try:
        result = subprocess.run(["openssl", "asn1parse", "-inform", "DER", "-in", filename],
                                env=environment, capture_output=True, timeout=20)
    except OSError as error:
        print("OpenSSL diagnostic failed to start: {}".format(error), file=sys.stderr)
        return 127
    except subprocess.TimeoutExpired:
        print("OpenSSL diagnostic exceeded 20 seconds", file=sys.stderr)
        return 124
    sys.stderr.buffer.write(result.stdout + result.stderr)
    sys.stderr.buffer.write("OpenSSL diagnostic exit status: {}\n".format(result.returncode).encode())
    if result.returncode:
        return result.returncode if result.returncode > 0 else 128 - result.returncode
    lines = result.stdout.splitlines()
    pattern = rb"\s*0:d=0\s+hl=\d+\s+l=\s*\d+\s+prim:\s+OBJECT\s*:(.*)"
    match = re.fullmatch(pattern, lines[0]) if len(lines) == 1 else None
    if match is None or not match.group(1):
        print("OpenSSL did not return exactly one complete OBJECT record", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(match.group(1) + b"\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
