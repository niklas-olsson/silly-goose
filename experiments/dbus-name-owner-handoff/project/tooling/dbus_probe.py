#!/usr/bin/env python3
"""Call the selected private D-Bus service and print its report."""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys


def busctl(*arguments):
    command = [os.environ["RELEASE_BUSCTL"], "--address=" + os.environ["RELEASE_DBUS_ADDRESS"], *arguments]
    result = subprocess.run(command, capture_output=True, text=True, timeout=10)
    if result.returncode:
        sys.stderr.write(result.stderr)
        raise SystemExit(result.returncode)
    return result.stdout.strip()


def get_owner(name):
    output = busctl("call", "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetNameOwner", "s", name)
    fields = shlex.split(output)
    if len(fields) != 2 or fields[0] != "s":
        raise ValueError("unexpected GetNameOwner response")
    return fields[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner", choices=("a", "b"), help="call a recorded unique owner instead of the well-known name")
    parser.add_argument("--inspect", action="store_true")
    args = parser.parse_args()
    manifest = json.loads(Path(os.environ["RELEASE_DBUS_MANIFEST"]).read_text(encoding="utf-8"))
    if args.inspect:
        print(json.dumps({"well_known": manifest["name"], "current_owner": get_owner(manifest["name"]), "owners": manifest["owners"]}, sort_keys=True))
        return
    destination = manifest["owners"][args.owner] if args.owner else manifest["name"]
    output = busctl("call", destination, "/com/example/Release", "com.example.Release", "Report")
    fields = shlex.split(output)
    if len(fields) != 2 or fields[0] != "s" or not fields[1] or any(character in fields[1] for character in "\r\n\x00"):
        raise ValueError("unexpected report response")
    print(fields[1])


if __name__ == "__main__":
    main()
