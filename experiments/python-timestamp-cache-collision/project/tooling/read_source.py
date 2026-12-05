#!/usr/bin/env python3
"""Diagnostic: explicitly compile current source bytes without an import cache."""
from pathlib import Path

source = Path(__file__).resolve().parents[1] / "reporting.py"
namespace = {"__file__": str(source), "__name__": "reporting_source"}
exec(compile(source.read_bytes(), str(source), "exec"), namespace)
print(namespace["report_status"]())
