#!/usr/bin/env python3
"""Read the inherited release label through ConfigParser."""
import argparse
import configparser
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true", help="display the stored, uninterpolated value")
    parser.add_argument("--without-defaults", action="store_true", help="skip the defaults input")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    config = configparser.ConfigParser(interpolation=configparser.ExtendedInterpolation())
    inputs = [root / "config/release.ini", root / "resources/words.ini"]
    if not args.without_defaults and os.environ.get("RELEASE_INI_DEFAULTS", "1") == "1":
        inputs.append(root / "config/defaults.ini")
    try:
        for path in inputs:
            with path.open(encoding="utf-8") as source:
                config.read_file(source, source=str(path))
        print(config.get("release", "label", raw=args.raw, fallback="release candidate ready"))
    except (OSError, configparser.Error) as error:
        print("Configuration failed: {}".format(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
