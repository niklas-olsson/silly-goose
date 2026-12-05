#!/usr/bin/env python3
"""Call an activatable private D-Bus service and print its report."""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys


def call_service():
    command = [os.environ["RELEASE_BUSCTL"], "--address=" + os.environ["RELEASE_DBUS_ADDRESS"], "call", os.environ["RELEASE_DBUS_NAME"], "/com/example/Release", "com.example.Release", "Report"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=10)
    if result.returncode:
        sys.stderr.write(result.stderr)
        raise SystemExit(result.returncode)
    fields = shlex.split(result.stdout)
    if len(fields) != 2 or fields[0] != "s":
        raise ValueError("unexpected D-Bus response")
    return fields[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", action="store_true")
    args = parser.parse_args()
    marker = Path(os.environ["RELEASE_DBUS_MARKER"])
    before = marker.exists()
    value = call_service()
    after = marker.exists()
    if args.evidence:
        evidence = json.loads(marker.read_text(encoding="utf-8")) if after else None
        print(json.dumps({"before": before, "after": after, "value": value, "service": evidence}, sort_keys=True))
    else:
        print(value)


if __name__ == "__main__":
    main()
