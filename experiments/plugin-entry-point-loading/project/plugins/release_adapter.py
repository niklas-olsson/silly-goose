"""Adapt a release report through a local vocabulary and layout."""

import json
from pathlib import Path


CALL_COUNT = 0


def report_status():
    global CALL_COUNT
    CALL_COUNT += 1
    project = Path(__file__).resolve().parent.parent
    settings = json.loads((project / "config" / "reporting.json").read_text(encoding="utf-8"))
    labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
    return settings["separator"].join(labels[field] for field in settings["fields"])
