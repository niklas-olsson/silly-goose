from __future__ import annotations

import json
from pathlib import Path


def release_type():
    root = Path(__file__).resolve().parent
    layout = json.loads((root / "config/layout.json").read_text())
    labels = json.loads((root / "config/labels.json").read_text())
    value = layout["separator"].join(labels[field] for field in layout["fields"])
    return type(value, (), {})


def current_release() -> release_type():
    return "release candidate ready"
