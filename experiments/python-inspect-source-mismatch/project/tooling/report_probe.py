#!/usr/bin/env python3
"""Load a report function, inspect its source location, or call the live object."""
import argparse
import hashlib
import inspect
import json
import os
from pathlib import Path
import sys
import tempfile


def load_function(project, source_only=False):
    reference = project / "api" / "status.py"
    visible = reference.read_text()
    generated = not source_only and os.environ.get("RELEASE_REPORT_GENERATED") == "1"
    source = visible
    if generated:
        layout = json.loads((project / "config" / "report.json").read_text())
        labels = json.loads((project / "resources" / "labels.json").read_text())
        value = layout["separator"].join(labels[field] for field in layout["fields"])
        template = (project / "resources" / "report.py.in").read_text()
        if template.count("@VALUE@") != 1:
            raise ValueError("report template requires exactly one value marker")
        source = template.replace("@VALUE@", repr(value))
    state = project / ".state"
    state.mkdir(exist_ok=True)
    evidence = Path(tempfile.mkdtemp(prefix="probe-", dir=state))
    (evidence / "compiled-source.py").write_text(source)
    namespace = {"__name__": "release_report", "__file__": str(reference)}
    exec(compile(source, str(reference), "exec"), namespace)
    function = namespace["report_status"]
    record = {
        "generated": generated,
        "code_filename": function.__code__.co_filename,
        "first_line": function.__code__.co_firstlineno,
        "compiled_source_path": str(evidence / "compiled-source.py"),
        "compiled_source_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "visible_source_sha256": hashlib.sha256(visible.encode()).hexdigest(),
        "constants": function.__code__.co_consts,
    }
    (evidence / "provenance.json").write_text(json.dumps(record, indent=2) + "\n")
    return function, record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    view = parser.add_mutually_exclusive_group()
    view.add_argument("--inspect", action="store_true", help="print inspect.getsource of the live function")
    view.add_argument("--provenance", action="store_true", help="print compilation evidence")
    parser.add_argument("--source-only", action="store_true", help="compile the visible source directly")
    args = parser.parse_args()
    try:
        function, evidence = load_function(Path(__file__).resolve().parents[1], args.source_only)
        if args.inspect:
            sys.stdout.write(inspect.getsource(function))
        elif args.provenance:
            print(json.dumps(evidence, indent=2))
        else:
            print(function())
        return 0
    except (OSError, ValueError, KeyError, TypeError, SyntaxError) as error:
        print("Cannot inspect release function: {}".format(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
