"""Render the configured report label."""

import json
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]
reporting = json.loads((PROJECT / "config" / "reporting.json").read_text(encoding="utf-8"))
labels = json.loads((PROJECT / "resources" / "labels.json").read_text(encoding="utf-8"))
print(reporting["separator"].join(labels[key] for key in reporting["plan_label"]))
