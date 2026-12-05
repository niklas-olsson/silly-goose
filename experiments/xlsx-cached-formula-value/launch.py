#!/usr/bin/env python3
"""Create a formula workbook whose stored result differs by experiment mode."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET

from openpyxl import Workbook

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
ET.register_namespace("", NS)


def prepare(root: Path, control: bool) -> Path:
    runs = root / ".runs"
    if runs.is_symlink():
        raise ValueError("generated runs directory must not be a symlink")
    runs.mkdir(exist_ok=True)
    project = Path(tempfile.mkdtemp(prefix="trial-", dir=runs)) / "project"
    shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.xlsx"))
    config = json.loads((project / "config/layout.json").read_text())
    labels = json.loads((project / "config/labels.json").read_text())
    active = config["separator"].join(labels[field] for field in config["fields"])
    cached = config["ordinary"] if control else active
    if any(not isinstance(value, str) or not value or any(c in value for c in "\r\n\x00")
           for value in (config["ordinary"], cached)):
        raise ValueError("formula and cached result must be single nonempty lines")
    path = project / "resources/report.xlsx"
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Report"
    worksheet["A1"] = '="{}"'.format(config["ordinary"].replace('"', '""'))
    workbook.calculation.calcMode = "manual"
    workbook.calculation.fullCalcOnLoad = False
    workbook.calculation.forceFullCalc = False
    workbook.save(path)
    with zipfile.ZipFile(path, "r") as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    sheet_name = "xl/worksheets/sheet1.xml"
    document = ET.fromstring(files[sheet_name])
    cell = document.find(f".//{{{NS}}}c[@r='A1']")
    if cell is None:
        raise ValueError("generated workbook lacks A1")
    cell.set("t", "str")
    value = cell.find(f"{{{NS}}}v")
    if value is None:
        value = ET.SubElement(cell, f"{{{NS}}}v")
    value.text = cached
    files[sheet_name] = ET.tostring(document, encoding="utf-8", xml_declaration=False)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return project


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    try:
        project = prepare(Path(__file__).resolve().parent, args.control)
        os.chdir(project)
        os.execvpe(command[0], command, os.environ.copy())
    except FileNotFoundError:
        print(f"Executable not found: {command[0]}", file=sys.stderr)
        return 127
    except PermissionError:
        print(f"Executable is not runnable: {command[0]}", file=sys.stderr)
        return 126
    except (OSError, ValueError, KeyError, TypeError, ImportError, zipfile.BadZipFile) as error:
        parser.error(f"cannot prepare workbook fixture: {error}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
