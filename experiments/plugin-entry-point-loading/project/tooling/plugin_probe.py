#!/usr/bin/env python3
"""Discover, load and call one release-report entry point from private metadata."""

import argparse
from importlib import metadata
from pathlib import Path
import sys


PLUGIN_ROOT = Path(__file__).resolve().parent.parent / "plugins"
GROUP = "silly_goose.release_report"


def discover_plugin():
    matches = [entry for distribution in metadata.distributions(path=[str(PLUGIN_ROOT)])
               for entry in distribution.entry_points
               if entry.group == GROUP and entry.name == "status"]
    if len(matches) != 1:
        raise ValueError("expected exactly one private release-report entry point, found {}".format(len(matches)))
    return matches[0]


def load_plugin(entry):
    # This application explicitly makes its private plugin directory importable.
    sys.path.insert(0, str(PLUGIN_ROOT))
    callback = entry.load()
    if not callable(callback):
        raise TypeError("the selected entry point is not callable")
    return callback


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata-only", action="store_true", help="show the declaration without loading plugin code")
    args = parser.parse_args()
    try:
        entry = discover_plugin()
        if args.metadata_only:
            print("{} = {}".format(entry.name, entry.value))
            return 0
        result = load_plugin(entry)()
        if not isinstance(result, str) or "\n" in result or "\r" in result:
            raise TypeError("the report plugin must return a single text line")
    except (OSError, ValueError, TypeError, AttributeError, ImportError, RuntimeError, KeyError) as error:
        print("Release plugin failed: {}: {}".format(type(error).__name__, error), file=sys.stderr)
        return 2
    print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
