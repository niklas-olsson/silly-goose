#!/usr/bin/env python3
import json
from pathlib import Path

project = Path(__file__).resolve().parents[1]
layout = json.loads((project / "config/report.json").read_text(encoding="utf-8"))
labels = json.loads((project / "resources/labels.json").read_text(encoding="utf-8"))
print(layout["separator"].join(labels[field] for field in layout["fields"]))
