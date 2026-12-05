"""Alternate cache implementation, compiled with the visible module's filename."""


def report_status():
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parent
    settings = json.loads((root / "config" / "reporting.json").read_text(encoding="utf-8"))
    labels = json.loads((root / "resources" / "labels.json").read_text(encoding="utf-8"))
    return settings["separator"].join(labels[field] for field in settings["fields"])
