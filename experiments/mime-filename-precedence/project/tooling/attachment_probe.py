#!/usr/bin/env python3
"""Read an attachment filename through Python's real MIME message API."""
import argparse
from email import policy
from email.parser import BytesParser
import json
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, help="inspect this explicit local message")
    view = parser.add_mutually_exclusive_group()
    view.add_argument("--type-name", action="store_true", help="read only the legacy Content-Type name parameter")
    view.add_argument("--raw-disposition", action="store_true", help="show the original encoded header value")
    view.add_argument("--body", action="store_true", help="show decoded body bytes")
    view.add_argument("--evidence", action="store_true", help="show parsed filename and parameter provenance")
    args = parser.parse_args()
    try:
        selected = args.file or Path(os.environ["RELEASE_MIME_FILE"])
        message = BytesParser(policy=policy.default).parsebytes(selected.read_bytes())
        if message.defects or any(header.defects for header in message.values()):
            raise ValueError("message has MIME parsing defects")
        if len(message.get_all("Content-Type", [])) != 1 or len(message.get_all("Content-Disposition", [])) != 1:
            raise ValueError("message requires exactly one type and disposition header")
        if args.raw_disposition:
            for name, value in message.raw_items():
                if name.lower() == "content-disposition":
                    print(value)
                    return 0
        if args.body:
            sys.stdout.buffer.write(message.get_payload(decode=True))
            return 0
        if args.evidence:
            print(json.dumps({"file": str(selected), "filename": message.get_filename(),
                              "type_name": message.get_param("name"),
                              "disposition_filename": message.get_param("filename", header="Content-Disposition"),
                              "content_type": message.get_content_type()}, indent=2))
            return 0
        value = message.get_param("name") if args.type_name else message.get_filename()
        if not isinstance(value, str) or not value or any(character in value for character in "\r\n\x00"):
            raise ValueError("expected one nonempty filename line")
        print(value)
        return 0
    except (OSError, ValueError, KeyError, TypeError) as error:
        print("Cannot inspect attachment label: {}".format(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
