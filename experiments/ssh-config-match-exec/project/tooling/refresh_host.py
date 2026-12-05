#!/usr/bin/env python3
"""Refresh a generated SSH include from local release-label fields."""
import json
from pathlib import Path
import sys


def main():
    project = Path(__file__).resolve().parents[1]
    state = project / ".state"
    try:
        state.mkdir(exist_ok=True)
        with (state / "invocations.log").open("a", encoding="utf-8") as witness:
            witness.write("refresh started\n")
        layout = json.loads((project / "config" / "endpoint.json").read_text(encoding="utf-8"))
        labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
        value = layout["separator"].join(labels[field] for field in layout["fields"])
        if not value or any(character in value for character in '\r\n\x00"\\%'):
            raise ValueError("endpoint label cannot contain SSH quoting or expansion syntax")
        temporary = state / "endpoint.tmp"
        temporary.write_text('HostName "' + value + '"\n', encoding="utf-8")
        temporary.replace(state / "endpoint.conf")
    except (OSError, ValueError, KeyError, TypeError) as error:
        print("endpoint refresh failed: {}".format(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
