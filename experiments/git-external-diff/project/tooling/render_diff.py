"""Render the configured review summary for Git's external diff interface."""

import json
from pathlib import Path


def main():
    project = Path(__file__).resolve().parents[1]
    settings = json.loads(
        (project / "config" / "diff-format.json").read_text(encoding="utf-8")
    )
    labels = json.loads(
        (project / "resources" / "labels.json").read_text(encoding="utf-8")
    )
    print(settings["separator"].join(labels[field] for field in settings["fields"]))


if __name__ == "__main__":
    main()
