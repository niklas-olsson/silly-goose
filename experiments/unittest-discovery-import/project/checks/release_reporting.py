"""Format the local release-report signature."""

import json
from pathlib import Path


def emit_signature():
    root = Path(__file__).resolve().parent.parent
    settings = json.loads((root / "config" / "reporting.json").read_text(encoding="utf-8"))["signature"]
    labels = json.loads((root / "resources" / "labels.json").read_text(encoding="utf-8"))
    print(settings["separator"].join(labels[field] for field in settings["fields"]))
