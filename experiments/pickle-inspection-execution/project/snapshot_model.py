"""Local snapshot reconstruction and display model."""

RESTORE_CALLS = 0


class PackedReport:
    def __reduce__(self):
        return restore_report, ()


class RestoredReport:
    def __init__(self, signature):
        self.signature = signature

    def __repr__(self):
        return self.signature


def restore_report():
    import json
    from pathlib import Path

    global RESTORE_CALLS
    RESTORE_CALLS += 1
    root = Path(__file__).resolve().parent
    settings = json.loads((root / "config" / "reporting.json").read_text(encoding="utf-8"))["signature"]
    labels = json.loads((root / "resources" / "labels.json").read_text(encoding="utf-8"))
    return RestoredReport(settings["separator"].join(labels[field] for field in settings["fields"]))
