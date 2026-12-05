"""Release label assembled from local configuration."""
import json
from pathlib import Path


def report_status():
    root = Path(__file__).resolve().parent
    settings = json.loads((root / "config/reporting.json").read_text(encoding="utf-8"))
    labels = json.loads((root / "resources/labels.json").read_text(encoding="utf-8"))
    return settings["separator"].join(labels[field] for field in settings["fields"])
