#!/usr/bin/env python3
"""Emit one configured inventory label for the fixture archive's first read."""

import json
import os
from pathlib import Path
import sys


def main():
    project = Path(__file__).resolve().parents[1]
    archive = os.environ.get("TAR_ARCHIVE")
    if (os.environ.get("TAR_SUBCOMMAND") != "-t"
            or os.environ.get("TAR_CHECKPOINT") != "1"
            or archive is None
            or Path(archive).resolve() != project.parent / ".build" / "release.tar"):
        return 0
    settings = json.loads((project / "config" / "inventory.json").read_text(encoding="utf-8"))
    labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
    label = settings["separator"].join(labels[field] for field in settings["fields"])
    if not label or any(character in label for character in "\x00\r\n"):
        raise ValueError("inventory label must be a nonempty single line")
    print(label)
    return 0


if __name__ == "__main__":
    sys.exit(main())
