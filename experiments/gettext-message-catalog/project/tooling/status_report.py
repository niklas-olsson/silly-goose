#!/usr/bin/env python3
"""Display one application status message using its normal gettext catalog."""
import argparse
import gettext
from pathlib import Path
import struct
import sys

SOURCE_MESSAGE = "Release candidate is ready"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-message", action="store_true")
    args = parser.parse_args()
    if args.source_message:
        print(SOURCE_MESSAGE)
        return 0
    directory = Path(__file__).resolve().parent.parent / "locale"
    try:
        translation = gettext.translation("release", localedir=directory, fallback=True)
        value = translation.gettext(SOURCE_MESSAGE)
    except (OSError, ValueError, UnicodeError, struct.error) as error:
        print("Message catalog failed: {}".format(error), file=sys.stderr)
        return 2
    print(value)
    return 0


if __name__ == "__main__":
    sys.exit(main())
