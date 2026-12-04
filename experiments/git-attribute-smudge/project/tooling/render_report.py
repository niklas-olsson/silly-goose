"""Render a repository report for the working-tree representation."""

import json
from pathlib import Path
import sys


def main():
    sys.stdin.buffer.read()
    project = Path(__file__).resolve().parents[1]
    settings = json.loads((project / "config" / "reporting.json").read_text(encoding="utf-8"))
    labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
    print(settings["separator"].join(labels[field] for field in settings["fields"]))


if __name__ == "__main__":
    main()
