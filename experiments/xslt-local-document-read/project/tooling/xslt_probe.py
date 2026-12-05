#!/usr/bin/env python3
"""Transform a local report whose stylesheet reads a second local document."""
import argparse
import os
from pathlib import Path
import sys

from lxml import etree


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deny-read", action="store_true", help="deny document() file access")
    parser.add_argument("--labels", choices=("active", "control"), help="select an explicit local label document")
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]
    mode = args.labels or os.environ.get("RELEASE_XSLT_LABELS", "active")
    if mode not in ("active", "control"):
        parser.error("unknown label selection")
    try:
        source = etree.parse(str(project / "resources/source.xml"))
        stylesheet = etree.parse(str(project / "config/report.xsl"))
        access = etree.XSLTAccessControl(
            read_file=not args.deny_read,
            write_file=False,
            create_dir=False,
            read_network=False,
            write_network=False,
        )
        transform = etree.XSLT(stylesheet, access_control=access)
        labels = project / "resources" / (mode + "-labels.xml")
        result = transform(source, labels_uri=etree.XSLT.strparam(labels.resolve().as_uri()))
        value = bytes(result)
        decoded = value.decode("utf-8")
        if not decoded.endswith("\n") or not decoded[:-1] or any(character in decoded[:-1] for character in "\r\n\x00"):
            raise ValueError("transform must produce one nonempty line")
    except (OSError, ValueError, UnicodeError, etree.Error) as error:
        print("XSLT report failed: {}".format(error), file=sys.stderr)
        return 2
    sys.stdout.buffer.write(value)
    return 0


if __name__ == "__main__":
    sys.exit(main())
