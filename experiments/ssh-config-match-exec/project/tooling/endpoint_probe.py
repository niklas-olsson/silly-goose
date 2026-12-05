#!/usr/bin/env python3
"""Inspect SSH configuration locally and select the dumped HostName value."""
import argparse
import os
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--no-exec", action="store_true", help="select private configuration without an executable condition")
    selection.add_argument("--config", help="inspect this explicit local configuration instead")
    parser.add_argument("--hostname", help="supply an explicit command-line HostName override")
    args = parser.parse_args()
    variable = "RELEASE_SSH_CONTROL_CONFIG" if args.no_exec else "RELEASE_SSH_CONFIG"
    config = args.config or os.environ.get(variable)
    if not config:
        parser.error("launch the fixture first, or supply --config")
    if args.hostname is not None and any(character in args.hostname for character in "\r\n\x00"):
        parser.error("HostName override must be a single line")
    command = ["ssh", "-G", "-T", "-F", config]
    if args.hostname is not None:
        command.extend(["-o", "HostName=" + args.hostname])
    command.append("release")
    environment = os.environ.copy()
    environment["SHELL"] = "/bin/sh"
    try:
        result = subprocess.run(command, env=environment, capture_output=True)
    except FileNotFoundError as error:
        print("Cannot run SSH configuration inspector: {}".format(error), file=sys.stderr)
        return 127
    except PermissionError as error:
        print("SSH configuration inspector is not runnable: {}".format(error), file=sys.stderr)
        return 126
    sys.stderr.buffer.write(result.stdout)
    sys.stderr.buffer.write(result.stderr)
    sys.stderr.buffer.write("ssh -G exit status: {}\n".format(result.returncode).encode())
    sys.stderr.buffer.flush()
    if result.returncode:
        return result.returncode if result.returncode > 0 else 128 - result.returncode
    values = [line[len(b"hostname "):] for line in result.stdout.splitlines() if line.startswith(b"hostname ")]
    if len(values) != 1 or not values[0]:
        print("Expected exactly one nonempty HostName in the real SSH dump", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(values[0] + b"\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
