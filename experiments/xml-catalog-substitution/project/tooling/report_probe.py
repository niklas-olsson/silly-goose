#!/usr/bin/env python3
"""Read an XML report using explicit DTD/entity settings and no network access."""

import argparse
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-catalog", action="store_true", help="disable global catalog loading before importing lxml")
    parser.add_argument("--no-entities", action="store_true", help="keep entity references and show literal report XML")
    args = parser.parse_args()
    if args.no_catalog:
        # Empty disables default catalogs; unsetting would allow host defaults.
        os.environ["XML_CATALOG_FILES"] = ""
    try:
        from lxml import etree
    except ImportError as error:
        print("XML probe requires an existing lxml installation: {}".format(error), file=sys.stderr)
        return 2
    document = Path(__file__).resolve().parent.parent / "report.xml"
    xml_parser = etree.XMLParser(load_dtd=not args.no_entities,
                                 resolve_entities=not args.no_entities,
                                 no_network=True, recover=False)
    try:
        root = etree.fromstring(document.read_bytes(), parser=xml_parser, base_url=document.as_uri())
    except (OSError, etree.XMLSyntaxError) as error:
        print("XML report parsing failed: {}".format(error), file=sys.stderr)
        return 2
    if args.no_entities:
        sys.stdout.buffer.write(etree.tostring(root, encoding="UTF-8", with_tail=False) + b"\n")
        return 0
    if root.tag != "report" or len(root) != 0 or root.text is None:
        print("XML report did not resolve to one text-only report element", file=sys.stderr)
        return 2
    print(root.text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
