#!/usr/bin/env python3
"""Run an isolated CMake configure and report the generated label."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--without-include", action="store_true", help="omit the top-level include")
    parser.add_argument("--trace", action="store_true", help="retain CMake's trace for the include")
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]
    cmake = os.environ.get("RELEASE_CMAKE") or shutil.which("cmake")
    if not cmake:
        parser.error("CMake is required")
    state = project / ".state"
    state.mkdir(exist_ok=True)
    build = Path(tempfile.mkdtemp(prefix="configure-", dir=state))
    command = [cmake, "-S", str(project), "-B", str(build)]
    active = os.environ.get("RELEASE_CMAKE_INCLUDE", "1") == "1" and not args.without_include
    if active:
        command.append("-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=" + str(project / "config/active.cmake"))
        if args.trace:
            command.extend(["--trace-expand", "--trace-source=" + str(project / "config/active.cmake")])
    result = subprocess.run(command, cwd=project, capture_output=True)
    (build / "command.json").write_text(json.dumps({"argv": command, "status": result.returncode}, indent=2) + "\n")
    (build / "cmake.stdout").write_bytes(result.stdout)
    (build / "cmake.stderr").write_bytes(result.stderr)
    if result.returncode:
        sys.stderr.buffer.write(result.stdout)
        sys.stderr.buffer.write(result.stderr)
        return result.returncode if result.returncode >= 0 else 128 - result.returncode
    if args.trace:
        sys.stderr.buffer.write(result.stderr)
    try:
        data = (build / "report.txt").read_bytes()
        value = data.decode("utf-8")
        if not value.endswith("\n") or not value[:-1] or any(character in value[:-1] for character in "\r\n\x00"):
            raise ValueError("configured report must be one nonempty line")
    except (OSError, UnicodeError, ValueError) as error:
        print("Configured report failed: {}".format(error), file=sys.stderr)
        return 2
    sys.stdout.buffer.write(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
