#!/usr/bin/env python3
"""Launch with private OpenSSL object-name mappings for one unchanged ASN.1 OID."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile


def base128(number):
    result = [number & 127]
    number >>= 7
    while number:
        result.insert(0, 128 | (number & 127))
        number >>= 7
    return bytes(result)


def prepare(root):
    project = root / "project"
    settings = json.loads((project / "resources" / "oid.json").read_text(encoding="utf-8"))
    arcs = settings["arcs"]
    if (len(arcs) < 2 or any(type(value) is not int or value < 0 for value in arcs)
            or arcs[0] not in (0, 1, 2) or (arcs[0] < 2 and arcs[1] > 39)):
        raise ValueError("unsupported OID arc sequence")
    content = base128(40 * arcs[0] + arcs[1]) + b"".join(base128(value) for value in arcs[2:])
    if len(content) >= 128:
        raise ValueError("fixture OID must fit the short DER length form")
    labels = json.loads((project / "resources" / "labels.json").read_text(encoding="utf-8"))
    if any(not isinstance(value, str) or not value.isascii() or not value.isalpha() for value in labels.values()):
        raise ValueError("OID vocabulary must contain ASCII alphabetic words")
    build = root / ".build"
    build.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=build))
    (trial / "record.der").write_bytes(b"\x06" + bytes([len(content)]) + content)
    (trial / "vocabulary.cnf").write_text("[vocabulary]\n" + "".join(
        "{} = {}\n".format(key, value) for key, value in labels.items()), encoding="ascii")
    numeric = ".".join(str(value) for value in arcs)
    for mode in ("active", "control"):
        template = (project / "config" / (mode + ".cnf")).read_text(encoding="ascii")
        (trial / (mode + ".cnf")).write_text(template.replace("@OID@", numeric), encoding="ascii")
    return trial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="select a private configuration without OID aliases")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    try:
        trial = prepare(root)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error("cannot prepare OpenSSL fixture: {}".format(error))
    environment = os.environ.copy()
    environment["OPENSSL_CONF"] = str(trial / ("control.cnf" if args.control else "active.cnf"))
    environment["OPENSSL_CONF_INCLUDE"] = str(trial)
    environment["RELEASE_OID_DATA"] = str(trial / "record.der")
    environment["RELEASE_OID_CONTROL_CONF"] = str(trial / "control.cnf")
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
