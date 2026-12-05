#!/usr/bin/env python3
"""Read a report through an application-defined YAML constructor."""
import argparse
import json
import os
from pathlib import Path
import sys

import yaml

TAG = "!release-report"


class ReleaseLoader(yaml.SafeLoader):
    """SafeLoader plus one explicit application constructor."""


def construct_release(loader, node):
    project = Path(__file__).resolve().parents[1]
    mapping = loader.construct_mapping(node, deep=True)
    labels = json.loads((project / "resources/labels.json").read_text(encoding="utf-8"))
    fields = mapping["fields"]
    separator = mapping["separator"]
    if not isinstance(fields, list) or not fields or not all(isinstance(item, str) for item in fields):
        raise ValueError("fields must be a nonempty string list")
    if not isinstance(separator, str):
        raise ValueError("separator must be a string")
    return separator.join(labels[field] for field in fields)


ReleaseLoader.add_constructor(TAG, construct_release)


def raw_fallback(document):
    root = yaml.compose(document)
    if not isinstance(root, yaml.MappingNode):
        raise ValueError("top level must be a mapping")
    for key_node, value_node in root.value:
        if key_node.value != "report" or not isinstance(value_node, yaml.MappingNode):
            continue
        for child_key, child_value in value_node.value:
            if child_key.value == "fallback" and isinstance(child_value, yaml.ScalarNode):
                return child_value.value
    raise ValueError("report fallback is missing")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true", help="inspect the fallback without constructing the tagged value")
    parser.add_argument("--safe", action="store_true", help="try the unextended SafeLoader")
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]
    path = project / "config/report.yaml"
    try:
        document = path.read_text(encoding="utf-8")
        mode = os.environ.get("RELEASE_YAML_MODE", "constructor")
        if args.raw or mode == "raw":
            value = raw_fallback(document)
        elif args.safe:
            value = yaml.safe_load(document)["report"]
        elif mode == "constructor":
            value = yaml.load(document, Loader=ReleaseLoader)["report"]
        else:
            raise ValueError("unsupported YAML mode")
        if not isinstance(value, str) or not value or any(character in value for character in "\r\n\x00"):
            raise ValueError("report label must be one nonempty line")
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as error:
        print("YAML report failed: {}".format(error), file=sys.stderr)
        return 2
    print(value)
    return 0


if __name__ == "__main__":
    sys.exit(main())
