#!/usr/bin/env python3
"""Launch with private Fontconfig post-match family-name editing."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET


def prepare(root, selected_font):
    project = root / "project"
    settings = json.loads((project / "config" / "font.json").read_text(encoding="utf-8"))
    if selected_font is None:
        candidates = []
        for directory in settings["system_font_directories"]:
            parent = Path(directory)
            if parent.is_dir():
                candidates.extend(path for path in sorted(parent.rglob("*"))
                                  if path.is_file() and path.suffix.lower() in (".ttf", ".otf"))
        if not candidates:
            raise ValueError("no system font found; supply --font with an existing TTF/OTF file")
        selected_font = candidates[0]
    selected_font = selected_font.resolve(strict=True)
    if not selected_font.is_file():
        raise ValueError("--font must identify a regular font file")
    labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
    label = settings["separator"].join(labels[field] for field in settings["fields"])
    if not label or any(character in label for character in "\r\n\x00"):
        raise ValueError("family label must be a nonempty single line")
    build = root / ".build"
    build.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=build))
    (trial / "fonts").mkdir()
    (trial / "cache").mkdir()
    copied_font = trial / "fonts" / ("fixture" + selected_font.suffix.lower())
    shutil.copyfile(selected_font, copied_font)
    for mode in ("active", "control"):
        config = ET.Element("fontconfig")
        ET.SubElement(config, "dir").text = str(trial / "fonts")
        ET.SubElement(config, "cachedir").text = str(trial / "cache")
        if mode == "active":
            rule = ET.SubElement(config, "match", target="font")
            edit = ET.SubElement(rule, "edit", name="family", mode="assign")
            ET.SubElement(edit, "string").text = label
        ET.ElementTree(config).write(trial / (mode + ".conf"), encoding="utf-8", xml_declaration=True)
    (trial / "font-record.json").write_text(json.dumps({
        "source": str(selected_font), "private_copy": str(copied_font),
        "sha256": hashlib.sha256(copied_font.read_bytes()).hexdigest(),
    }, indent=2) + "\n", encoding="utf-8")
    return trial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="omit post-match family-name editing")
    parser.add_argument("--font", type=Path, help="use this existing font instead of searching configured system directories")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    try:
        trial = prepare(root, args.font)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error("cannot prepare private font fixture: {}".format(error))
    environment = os.environ.copy()
    for name in ("FONTCONFIG_SYSROOT", "FC_DEBUG", "FC_DEBUG_MATCH_FILTER"):
        environment.pop(name, None)
    environment["FONTCONFIG_FILE"] = str(trial / ("control.conf" if args.control else "active.conf"))
    environment["FONTCONFIG_PATH"] = str(trial)
    environment["XDG_CACHE_HOME"] = str(trial / "xdg-cache")
    environment["RELEASE_FONT_CONTROL_CONF"] = str(trial / "control.conf")
    os.chdir(root / "project")
    try:
        os.execvpe(command[0], command, environment)
    except FileNotFoundError:
        print("Executable not found: {}".format(command[0]), file=sys.stderr)
        return 127
    except PermissionError:
        print("Executable is not runnable: {}".format(command[0]), file=sys.stderr)
        return 126


if __name__ == "__main__":
    sys.exit(main())
