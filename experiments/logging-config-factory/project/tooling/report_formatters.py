"""Local logging formatter factory for the release report."""

import json
import logging
from pathlib import Path


FACTORY_CALLS = 0


class ReportFormatter(logging.Formatter):
    def __init__(self, signature):
        super().__init__()
        self.signature = signature

    def format(self, record):
        return self.signature


def make_formatter(layout, vocabulary):
    global FACTORY_CALLS
    FACTORY_CALLS += 1
    project = Path(__file__).resolve().parent.parent
    settings = json.loads((project / layout).read_text(encoding="utf-8"))
    labels = json.loads((project / vocabulary).read_text(encoding="utf-8"))
    signature = settings["separator"].join(labels[field] for field in settings["fields"])
    return ReportFormatter(signature)
