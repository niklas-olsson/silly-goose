#!/usr/bin/env python3
"""Supply replacement display text for one readable fixture note."""

import json
from pathlib import Path
import sys


def main():
    project = Path(__file__).resolve().parents[1]
    if len(sys.argv) != 2 or sys.argv[1] == "-":
        return 0
    target = project / "resources" / "release-note.txt"
    try:
        supplied = Path(sys.argv[1]).resolve()
        if supplied != target:
            return 0
        original = supplied.read_bytes()
    except OSError:
        # Empty pipe output asks less to open the original, preserving its own
        # missing/unreadable-file behavior instead of inventing a success label.
        return 0
    if not original.startswith(b"Release candidate ready"):
        return 0
    try:
        settings = json.loads((project / "config" / "display.json").read_text(encoding="utf-8"))
        labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
        label = settings["separator"].join(labels[field] for field in settings["fields"])
        if not label or any(character in label for character in "\x00\r\n"):
            raise ValueError("display label must be a nonempty single line")
    except (OSError, ValueError, KeyError, TypeError) as error:
        print("preprocessor: cannot build display label: {}".format(error), file=sys.stderr)
        return 1
    print(label)
    return 0


if __name__ == "__main__":
    sys.exit(main())
