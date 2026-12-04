#!/usr/bin/env python3
"""Launch with private weekday display data or the ordinary C time locale."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


def build_locale(root):
    project = root / "project"
    settings = json.loads((project / "config" / "reporting.json").read_text(encoding="utf-8"))
    labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
    label = settings["separator"].join(labels[field] for field in settings["fields"])
    if not label or any(character not in "abcdefghijklmnopqrstuvwxyz " for character in label):
        raise ValueError("weekday label must use lowercase ASCII letters and spaces")
    template = (project / "config" / "time.locale.in").read_text(encoding="ascii")
    if template.count("@DAYS@") != 1:
        raise ValueError("time locale template needs exactly one day-list placeholder")
    source = template.replace("@DAYS@", ";".join('"' + label + '"' for _ in range(7)))
    build = root / ".build"
    build.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=build))
    (trial / "time.locale").write_text(source, encoding="ascii")
    charmap = ('<code_set_name> "ANSI_X3.4-1968"\n<mb_cur_min> 1\n<mb_cur_max> 1\nCHARMAP\n'
               + "".join("<U{:04X}> \\x{:02x}\n".format(i, i) for i in range(128))
               + "END CHARMAP\n")
    (trial / "ascii.charmap").write_text(charmap, encoding="ascii")
    compiler_environment = os.environ.copy()
    compiler_environment["LC_ALL"] = "C"
    result = subprocess.run([
        "localedef", "--no-archive", "-c", "-f", str(trial / "ascii.charmap"),
        "-i", str(trial / "time.locale"), str(trial / "compiled"),
    ], env=compiler_environment, capture_output=True, timeout=30)
    diagnostic = result.stderr.decode("utf-8", errors="replace")
    (trial / "compiler.log").write_text(
        "exit status: {}\n{}".format(result.returncode, diagnostic), encoding="utf-8")
    # This is intentionally a single-category locale. Do not ignore other errors.
    permitted_warning = re.compile(r"\[warning\] No definition for LC_(?!TIME\b)[A-Z_]+ category found")
    lines = diagnostic.splitlines()
    warnings_only = all(permitted_warning.fullmatch(line) for line in lines)
    category = trial / "compiled" / "LC_TIME"
    if (result.returncode not in (0, 1) or result.stdout or not warnings_only
            or (result.returncode == 1 and not lines) or not category.is_file()):
        raise RuntimeError("localedef failed or emitted unexpected diagnostics: " + diagnostic.strip())
    destination = trial / "locales" / "fixture"
    destination.mkdir(parents=True)
    shutil.copyfile(category, destination / "LC_TIME")
    return destination.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="select LC_TIME=C")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    try:
        locale_path = build_locale(root)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.TimeoutExpired) as error:
        parser.error("cannot build private locale: {}".format(error))
    # LOCPATH can disable system locale archives. Keep unrelated categories
    # on the built-in C locale in both modes, rather than depending on them.
    environment = {key: value for key, value in os.environ.items() if not key.startswith("LC_")}
    environment["LANG"] = "C"
    environment["LOCPATH"] = str(locale_path)
    environment["LC_TIME"] = "C" if args.control else "fixture"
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
