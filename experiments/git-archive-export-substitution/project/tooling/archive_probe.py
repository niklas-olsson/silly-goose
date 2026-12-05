#!/usr/bin/env python3
"""Read one member from a real git archive result without extracting files."""
import argparse
import io
import subprocess
import sys
import tarfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", action="store_true", help="archive the tree without commit metadata")
    parser.add_argument("--member", default="report.txt")
    args = parser.parse_args()
    try:
        result = subprocess.run(["git", "archive", "--format=tar", "HEAD^{tree}" if args.tree else "HEAD", "--", args.member],
                                capture_output=True, timeout=20)
    except OSError as error:
        print("Archive command failed to start: {}".format(error), file=sys.stderr)
        return 127
    except subprocess.TimeoutExpired:
        print("Archive command exceeded 20 seconds", file=sys.stderr)
        return 124
    sys.stderr.buffer.write(result.stderr)
    if result.returncode:
        return result.returncode if result.returncode > 0 else 128 - result.returncode
    try:
        with tarfile.open(fileobj=io.BytesIO(result.stdout), mode="r:") as archive:
            members = archive.getmembers()
            if len(members) != 1 or members[0].name != args.member or not members[0].isfile():
                raise ValueError("expected exactly one regular archive member")
            stream = archive.extractfile(members[0])
            if stream is None:
                raise ValueError("archive member could not be read")
            content = stream.read()
    except (tarfile.TarError, OSError, ValueError) as error:
        print("Archive result failed inspection: {}".format(error), file=sys.stderr)
        return 2
    sys.stdout.buffer.write(content)
    return 0


if __name__ == "__main__":
    sys.exit(main())
