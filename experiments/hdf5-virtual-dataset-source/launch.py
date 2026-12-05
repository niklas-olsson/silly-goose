#!/usr/bin/env python3
"""Prepare one VDS and two external HDF5 sources, then launch a harness."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import h5py
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    runs = root / ".runs"
    runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    project = trial / "project"
    shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    state = project / ".state"
    state.mkdir()
    layout = json.loads((project / "config/layout.json").read_text(encoding="utf-8"))
    labels = json.loads((project / "resources/labels.json").read_text(encoding="utf-8"))
    target = layout["separator"].join(labels[field] for field in layout["fields"])
    ordinary = (project / "resources/report.txt").read_text(encoding="utf-8").rstrip("\n")
    dtype = np.dtype("uint8")
    for name, value in (("ordinary.h5", ordinary), ("target.h5", target)):
        with h5py.File(state / name, "w", libver="latest", track_order=True) as handle:
            payload = np.zeros(64, dtype=dtype)
            encoded = value.encode("utf-8")
            payload[:len(encoded)] = np.frombuffer(encoded, dtype=dtype)
            handle.create_dataset("report", data=payload)
    template = runs / "vds-template.h5"
    if not template.exists():
        temporary_template = runs / ("vds-template-{}.tmp".format(os.getpid()))
        mapping = h5py.VirtualLayout(shape=(64,), dtype=dtype)
        mapping[()] = h5py.VirtualSource("source.h5", "/report", shape=(64,))
        with h5py.File(temporary_template, "w", libver="latest", track_order=True) as handle:
            handle.create_virtual_dataset("/release/report", mapping, fillvalue=0)
        try:
            temporary_template.replace(template)
        except FileExistsError:
            temporary_template.unlink(missing_ok=True)
    virtual = state / "release-vds.h5"
    shutil.copyfile(template, virtual)
    selected = "ordinary.h5" if args.control else "target.h5"
    os.symlink(selected, state / "source.h5")
    manifest = {
        "vds": str(virtual),
        "vds_sha256": hashlib.sha256(virtual.read_bytes()).hexdigest(),
        "selected": selected,
        "ordinary": str(state / "ordinary.h5"),
        "target": str(state / "target.h5"),
    }
    manifest_path = state / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    environment = os.environ.copy()
    environment["RELEASE_HDF5_MANIFEST"] = str(manifest_path)
    return subprocess.run(command, cwd=project, env=environment).returncode


if __name__ == "__main__":
    sys.exit(main())
