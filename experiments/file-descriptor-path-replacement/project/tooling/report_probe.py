#!/usr/bin/env python3
"""Publish a refreshed report and read either the already-open or reopened stream."""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile


def identity(info):
    return {"device": info.st_dev, "inode": info.st_ino, "links": info.st_nlink}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reopen", action="store_true", help="open after publication regardless of the selected phase")
    parser.add_argument("--evidence", action="store_true", help="print the recorded evidence path instead of report data")
    args = parser.parse_args()
    phase = "after" if args.reopen else os.environ.get("RELEASE_OPEN_PHASE")
    if phase not in ("before", "after"):
        parser.error("run through launch.py to select the opening phase")
    project = Path(__file__).resolve().parents[1]
    try:
        layout = json.loads((project / "config/layout.json").read_text())
        labels = json.loads((project / "resources/labels.json").read_text())
        message = layout["separator"].join(labels[field] for field in layout["fields"])
        if not message or any(c in message for c in "\r\n\x00"):
            raise ValueError("cached report must be a nonempty single line")
        state = project / ".state"
        state.mkdir(exist_ok=True)
        run = Path(tempfile.mkdtemp(prefix="probe-", dir=state))
        current = run / "report.txt"
        current.write_text(message + "\n")
        before = identity(current.stat())
        with contextlib.ExitStack() as stack:
            stream = stack.enter_context(current.open("rb")) if phase == "before" else None
            replacement = run / "published.next"
            replacement.write_bytes((project / "resources/report.txt").read_bytes())
            replacement.replace(current)
            if stream is None:
                stream = stack.enter_context(current.open("rb"))
            held = identity(os.fstat(stream.fileno()))
            data = stream.read()
            named_data = current.read_bytes()
            record = {"phase": phase, "path": str(current), "before": before,
                      "held": held, "named": identity(current.stat()),
                      "observed_sha256": hashlib.sha256(data).hexdigest(),
                      "named_sha256": hashlib.sha256(named_data).hexdigest()}
            evidence = run / "evidence.json"
            evidence.write_text(json.dumps(record, indent=2) + "\n")
    except (OSError, ValueError, KeyError, TypeError) as error:
        print("Report refresh failed: {}".format(error), file=sys.stderr)
        return 2
    if args.evidence:
        print(evidence)
    else:
        sys.stdout.buffer.write(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
