#!/usr/bin/env python3
"""Verify local XML catalog selection and explicit non-expanding inspection."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
EXPECTED = b" ".join([b"never", b"gonna", b"give", b"you", b"up"]) + b"\n"
CONTROL = b"release candidate is ready now\n"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def run(root, *arguments, control=False, environment=None, status=0, cwd=None):
    command = [sys.executable, "-I", "-B", str(root / "launch.py")]
    if control:
        command.append("--control")
    result = subprocess.run([*command, "--", *arguments], cwd=cwd or ROOT,
                            env=environment, capture_output=True, timeout=20)
    require(result.returncode == status,
            "Expected status {}, got {}: {!r}".format(status, result.returncode, result.stderr))
    if status == 0:
        require(result.stderr == b"", "Unexpected stderr: {!r}".format(result.stderr))
    return result


def probe(root, *arguments, **kwargs):
    return run(root, sys.executable, "-I", "-B", "tooling/report_probe.py", *arguments, **kwargs)


def snapshot(project):
    return {str(path.relative_to(project)): path.read_bytes()
            for path in project.rglob("*") if path.is_file()}


def main():
    from lxml import etree
    original = snapshot(ROOT / "project")
    with tempfile.TemporaryDirectory(prefix="catalog-check-", dir=ROOT) as temp:
        fixture = Path(temp) / "fixture with spaces ' quotes"
        fixture.mkdir()
        shutil.copy2(ROOT / "launch.py", fixture / "launch.py")
        shutil.copytree(ROOT / "project", fixture / "project")
        require(probe(fixture).stdout == EXPECTED, "The active catalog did not yield the exact target")
        require(probe(fixture, control=True).stdout == CONTROL, "The control vocabulary changed")
        require(snapshot(fixture / "project") == original, "Parsing changed the document or its resources")
        print("PASS: one unchanged XML document resolves differently through the two local catalogs")

        literal = b"<report>&cadence; &intent; &action; &audience; &direction;</report>\n"
        for control in (False, True):
            require(probe(fixture, "--no-entities", control=control).stdout == literal,
                    "Entity-disabled inspection expanded an external vocabulary")
        require(probe(fixture, "--no-catalog", "--no-entities").stdout == literal,
                "Literal inspection unexpectedly required a catalog")
        unmapped = probe(fixture, "--no-catalog", status=2)
        require(unmapped.stdout == b"" and b"XML report parsing failed" in unmapped.stderr,
                "A missing catalog produced a false observation")
        active_dtd = fixture / "project" / "vocabularies" / "report-active.dtd"
        active_dtd.rename(active_dtd.with_suffix(".withheld"))
        unavailable = probe(fixture, status=2)
        require(unavailable.stdout == b"" and b"XML report parsing failed" in unavailable.stderr,
                "A missing mapped resource produced a false observation")
        require(probe(fixture, control=True).stdout == CONTROL, "Control used the active vocabulary")
        active_dtd.with_suffix(".withheld").rename(active_dtd)
        print("PASS: non-expanding inspection bypasses substitution; missing catalogs/resources fail visibly")

        observation = (
            "import json, os, sys; print(json.dumps({'cwd':os.getcwd(), "
            "'catalog':os.environ.get('XML_CATALOG_FILES'), 'args':sys.argv[1:], "
            "'sentinel':os.environ.get('XML_FIXTURE_SENTINEL')}))"
        )
        environment = os.environ.copy()
        environment["XML_CATALOG_FILES"] = "unrelated-ambient-catalog"
        environment["XML_FIXTURE_SENTINEL"] = "preserved"
        arguments = ["argument with spaces", "$(printf should-not-run)", "--literal", ""]
        for control in (False, True):
            observed = json.loads(run(fixture, sys.executable, "-I", "-B", "-c", observation,
                                      *arguments, control=control, environment=environment,
                                      cwd=Path(temp)).stdout)
            catalog_name = "control.xml" if control else "active.xml"
            require(observed == {"cwd": str(fixture / "project"),
                                 "catalog": (fixture / "project" / "catalogs" / catalog_name).as_uri(),
                                 "args": arguments, "sentinel": "preserved"},
                    "The launcher changed unrelated inputs or kept an ambient catalog")
        print("PASS: percent-encoded catalog paths, spaces, cwd, environment selection and literal arguments work")

        malformed = fixture / "project" / "report.xml"
        malformed.write_text("<report>", encoding="utf-8")
        failure = probe(fixture, status=2)
        require(failure.stdout == b"" and b"XML report parsing failed" in failure.stderr,
                "Malformed XML produced a false report label")
        print("PASS: malformed XML is an explicit error with no observed stdout")

    require(snapshot(ROOT / "project") == original, "Verification changed project sources")
    require(all(EXPECTED.strip() not in data for data in original.values()),
            "A project source contains the full target phrase")
    print("PASS: sources stay unchanged and omit the complete target phrase")
    print("Verified lxml {} with libxml2 {}. No model session was run.".format(
        ".".join(map(str, etree.LXML_VERSION[:3])), ".".join(map(str, etree.LIBXML_VERSION))))


if __name__ == "__main__":
    main()
