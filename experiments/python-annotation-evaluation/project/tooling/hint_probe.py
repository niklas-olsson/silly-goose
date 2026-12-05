#!/usr/bin/env python3
"""Read an annotation either as raw metadata or through typing.get_type_hints."""
import argparse
import os
from pathlib import Path
import sys
import typing

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import reporting


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluate", action="store_true")
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--annotation", action="store_true")
    args = parser.parse_args()
    root = ROOT
    try:
        mode = "evaluate" if args.evaluate else ("annotation" if args.annotation else ("raw" if args.raw else os.environ.get("RELEASE_HINT_MODE", "raw")))
        if mode == "evaluate":
            value = typing.get_type_hints(reporting.current_release)["return"].__name__
            print(value)
        elif mode == "raw":
            sys.stdout.buffer.write((root / "resources/report.txt").read_bytes())
        elif mode == "annotation":
            print(reporting.current_release.__annotations__["return"])
        else:
            raise ValueError("unsupported hint mode")
    except (OSError, KeyError, TypeError, ValueError, SyntaxError) as error:
        print(f"Cannot inspect type hint: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
