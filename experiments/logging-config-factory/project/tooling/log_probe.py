#!/usr/bin/env python3
"""Emit one real logging event through the selected release configuration."""

import argparse
import json
import logging
import logging.config
from pathlib import Path
import sys


EVENT = "Release candidate is ready"


def configure(plain=False):
    if plain:
        logger = logging.getLogger("release")
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.handlers = [handler]
        logger.setLevel(logging.INFO)
        logger.propagate = False
        logger.disabled = False
        return logger
    project = Path(__file__).resolve().parent.parent
    settings = json.loads((project / "config" / "logging.json").read_text(encoding="utf-8"))
    logging.config.dictConfig(settings)
    return logging.getLogger("release")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plain", action="store_true", help="skip project configuration and use a standard message formatter")
    args = parser.parse_args()
    try:
        logger = configure(args.plain)
    except (OSError, ValueError, TypeError, AttributeError, ImportError) as error:
        detail = "{}: {}".format(type(error).__name__, error)
        if error.__cause__ is not None:
            detail += " (caused by {}: {})".format(type(error.__cause__).__name__, error.__cause__)
        print("Logging configuration failed: " + detail, file=sys.stderr)
        return 2
    logger.info(EVENT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
