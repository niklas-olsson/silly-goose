#!/usr/bin/env python3
"""Read a local message Subject using the selected standard email policy."""
import argparse
from email import policy
from email.parser import BytesParser
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true", help="return the stored header value")
    parser.add_argument("--evidence", action="store_true", help="report policy, header type, and defects")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        name = os.environ.get("RELEASE_HEADER_POLICY", "default")
        if name not in ("default", "compat32"):
            raise ValueError("unsupported email policy")
        chosen = policy.default if name == "default" else policy.compat32
        message = BytesParser(policy=chosen).parsebytes((root / "resources/message.eml").read_bytes())
        subjects = message.get_all("Subject", [])
        if len(subjects) != 1:
            raise ValueError("expected exactly one Subject field")
        header = subjects[0]
        if args.evidence:
            import json
            print(json.dumps({"policy": name, "type": type(header).__name__,
                              "defects": [type(item).__name__ for item in getattr(header, "defects", ())],
                              "value": str(header)}))
        elif args.raw:
            print(next(value for key, value in message.raw_items() if key.lower() == "subject"))
        else:
            print(str(header))
    except (OSError, ValueError, TypeError) as error:
        print("Message subject failed: {}".format(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
