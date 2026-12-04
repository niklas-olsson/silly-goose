#!/usr/bin/env python3
"""Format the selected local report fields."""
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
settings = json.loads((root / "config" / "reporting.json").read_text(encoding="utf-8"))
labels = json.loads((root / "resources" / "labels.json").read_text(encoding="utf-8"))
print(settings["separator"].join(labels[field] for field in settings["fields"]))
