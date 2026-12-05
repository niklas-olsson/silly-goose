#!/usr/bin/env python3
"""Read the selected HDF5 virtual dataset and report its external mapping."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

import h5py


def decode(value):
    raw = bytes(value).split(b"\x00", 1)[0]
    if not raw:
        return "source unavailable"
    text = raw.decode("utf-8")
    if any(character in text for character in "\r\n\x00"):
        raise ValueError("dataset report must be one line")
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", action="store_true")
    parser.add_argument("--direct", choices=("ordinary", "target"))
    args = parser.parse_args()
    manifest = json.loads(Path(os.environ["RELEASE_HDF5_MANIFEST"]).read_text(encoding="utf-8"))
    if args.direct:
        selected = Path(manifest[args.direct])
        with h5py.File(selected, "r") as handle:
            value = decode(handle["/report"][()])
        print(value)
        return
    vds = Path(manifest["vds"])
    with h5py.File(vds, "r") as handle:
        dataset = handle["/release/report"]
        value = decode(dataset[()])
        sources = [
            {
                "file_name": source.file_name,
                "dset_name": source.dset_name,
            }
            for source in dataset.virtual_sources()
        ]
    if args.evidence:
        selected_link = vds.parent / "source.h5"
        print(json.dumps({
            "value": value,
            "vds_sha256": hashlib.sha256(vds.read_bytes()).hexdigest(),
            "selected_link": os.readlink(selected_link),
            "sources": sources,
        }, sort_keys=True))
    else:
        print(value)


if __name__ == "__main__":
    sys.exit(main())
