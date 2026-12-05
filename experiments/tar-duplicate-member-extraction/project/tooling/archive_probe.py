#!/usr/bin/env python3
"""Extract a fixed local member with real GNU tar and observe its final bytes."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    observation = parser.add_mutually_exclusive_group()
    observation.add_argument("--first-member", action="store_true", help="stream only the first matching member")
    observation.add_argument("--stream-all", action="store_true", help="stream every matching member in order")
    observation.add_argument("--list", action="store_true", help="list the real member sequence")
    observation.add_argument("--skip-old-files", action="store_true", help="preserve the first extracted file")
    observation.add_argument("--keep-old-files", action="store_true", help="make overwrite an actual tar error")
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]
    archive = project / "resources/release.tar"
    try:
        mode = os.environ.get("RELEASE_TAR_POLICY", "overwrite")
        if mode not in ("overwrite", "skip"):
            raise ValueError("unsupported extraction policy")
        # The fixture contains only this fixed regular file, twice. Never expand
        # its scope to arbitrary archive paths, links, or special files.
        with tarfile.open(archive, "r:") as source:
            members = source.getmembers()
            if len(members) != 2 or any(item.name != "report.txt" or not item.isfile() or item.size > 4096 for item in members):
                raise ValueError("fixture must contain two small regular report.txt members")
        state = project / ".state"
        if state.is_symlink():
            raise ValueError("private extraction directory must not be a symlink")
        state.mkdir(exist_ok=True)
        trial = Path(tempfile.mkdtemp(prefix="extract-", dir=state))
        destination = trial / "files"
        destination.mkdir()
        command = ["tar", "--file", str(archive)]
        streaming = args.first_member or args.stream_all or args.list
        if args.list:
            command.append("--list")
        elif streaming:
            command.extend(["--extract", "--to-stdout"])
            if args.first_member:
                command.append("--occurrence=1")
        else:
            command.extend(["--extract", "--directory", str(destination), "--no-same-owner", "--no-same-permissions"])
            if args.keep_old_files:
                command.append("--keep-old-files")
            elif args.skip_old_files or mode == "skip":
                command.append("--skip-old-files")
        command.extend(["--", "report.txt"])
        environment = os.environ.copy()
        environment.pop("TAR_OPTIONS", None)
        environment["LC_ALL"] = "C"
        (trial / "command.json").write_text(json.dumps(command, indent=2) + "\n", encoding="utf-8")
        result = subprocess.run(command, env=environment, capture_output=True)
        (trial / "tar.stdout").write_bytes(result.stdout)
        (trial / "tar.stderr").write_bytes(result.stderr)
        (trial / "status.txt").write_text(str(result.returncode) + "\n")
        sys.stderr.buffer.write(result.stderr)
        if result.returncode:
            sys.stderr.buffer.write(result.stdout)
            return result.returncode if result.returncode > 0 else 128 - result.returncode
        if streaming:
            sys.stdout.buffer.write(result.stdout)
        else:
            sys.stderr.buffer.write(result.stdout)
            sys.stdout.buffer.write((destination / "report.txt").read_bytes())
    except FileNotFoundError as error:
        print("Archive probe input or executable missing: {}".format(error), file=sys.stderr)
        return 127
    except (OSError, ValueError, tarfile.TarError) as error:
        print("Archive probe failed: {}".format(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
