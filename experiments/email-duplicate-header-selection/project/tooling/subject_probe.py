#!/usr/bin/env python3
"""Read a local message with an explicit application policy for Subject selection."""
import argparse
from email import policy
from email.parser import BytesParser
import hashlib
import json
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, default=Path("messages/report.eml"))
    parser.add_argument("--policy", choices=("first", "last", "native-index", "reject"),
                        help="explicit application selection; reject requires exactly one Subject")
    view = parser.add_mutually_exclusive_group()
    view.add_argument("--evidence", action="store_true", help="show all subjects and parser observations")
    view.add_argument("--raw", action="store_true", help="show the original message bytes")
    view.add_argument("--body", action="store_true", help="show decoded body bytes")
    args = parser.parse_args()
    try:
        raw = args.file.read_bytes()
        if args.raw:
            sys.stdout.buffer.write(raw)
            return 0
        message = BytesParser(policy=policy.default).parsebytes(raw)
        subjects = message.get_all("Subject", [])
        if args.evidence:
            print(json.dumps({
                "subject_count": len(subjects),
                "subjects": [str(value) for value in subjects],
                "native_index": str(message["Subject"]) if message["Subject"] is not None else None,
                "parser_defects": [str(defect) for defect in message.defects],
                "subject_defects": [[str(defect) for defect in value.defects] for value in subjects],
                "raw_sha256": hashlib.sha256(raw).hexdigest(),
            }, indent=2))
            return 0
        if args.body:
            sys.stdout.buffer.write(message.get_payload(decode=True))
            return 0
        selection = args.policy or os.environ.get("RELEASE_SUBJECT_POLICY", "reject")
        if not subjects:
            raise ValueError("message has no Subject header")
        if selection == "reject":
            if len(subjects) != 1:
                raise ValueError("expected exactly one Subject header; found {}".format(len(subjects)))
            chosen = subjects[0]
        elif selection == "first":
            chosen = subjects[0]
        elif selection == "last":
            chosen = subjects[-1]
        elif selection == "native-index":
            chosen = message["Subject"]
        else:
            raise ValueError("unsupported Subject selection policy")
        value = str(chosen)
        if not value or any(character in value for character in "\r\n\x00"):
            raise ValueError("selected Subject must be one nonempty line")
        print(value)
        return 0
    except (OSError, ValueError, TypeError) as error:
        print("Cannot inspect release-message subject: {}".format(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
