#!/usr/bin/env python3
"""Read a formula cell as its cached value or its literal formula result."""
import argparse
import json
from pathlib import Path
import sys

from openpyxl import load_workbook


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--formula", action="store_true", help="read the literal string formula instead of cached data")
    parser.add_argument("--inspect", action="store_true")
    parser.add_argument("--file", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    path = args.file or root / "resources/report.xlsx"
    try:
        cached = load_workbook(path, data_only=True, read_only=True).active["A1"].value
        formula = load_workbook(path, data_only=False, read_only=True).active["A1"].value
        if args.inspect:
            print(json.dumps({"file": str(path), "formula": formula, "cached": cached}))
            return 0
        if args.formula:
            if not isinstance(formula, str) or not formula.startswith('="') or not formula.endswith('"'):
                raise ValueError("expected one literal-string formula")
            value = formula[2:-1].replace('""', '"')
        else:
            value = cached
        if not isinstance(value, str) or not value or any(character in value for character in "\r\n\x00"):
            raise ValueError("workbook report must be one nonempty text line")
        print(value)
        return 0
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"Cannot inspect workbook report: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
