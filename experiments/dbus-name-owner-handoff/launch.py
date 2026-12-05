#!/usr/bin/env python3
"""Start a private bus where a well-known name can move between two services."""
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time


def wait_for(path, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return
        time.sleep(0.02)
    raise TimeoutError("timed out waiting for {}".format(path))


def owner(address, busctl, name):
    result = subprocess.run([busctl, "--address=" + address, "call", "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetNameOwner", "s", name], capture_output=True, text=True, timeout=5)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "GetNameOwner failed")
    import shlex
    fields = shlex.split(result.stdout)
    if len(fields) != 2:
        raise RuntimeError("unexpected GetNameOwner response")
    return fields[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    root = Path(__file__).resolve().parent
    busctl = shutil.which("busctl")
    daemon = shutil.which("dbus-daemon")
    if not busctl or not daemon:
        parser.error("dbus-daemon and busctl are required")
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
    (state / "a.txt").write_text(ordinary + "\n", encoding="utf-8")
    (state / "b.txt").write_text(target + "\n", encoding="utf-8")
    runtime = trial / "runtime"
    runtime.mkdir(mode=0o700)
    daemon_env = os.environ.copy()
    daemon_env["XDG_RUNTIME_DIR"] = str(runtime)
    bus = subprocess.Popen([daemon, "--session", "--nofork", "--print-address=1", "--print-pid=1"], env=daemon_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    address = bus.stdout.readline().strip()
    bus_pid = bus.stdout.readline().strip()
    if not address or not bus_pid:
        raise RuntimeError("private bus did not start")
    service_env = os.environ.copy()
    service_env["DBUS_SESSION_BUS_ADDRESS"] = address
    name = "com.example.Release"
    ready_a, ready_b = state / "a.ready", state / "b.ready"
    release_a = state / "release-a"
    service = project / "tooling/dbus_service.py"
    a = subprocess.Popen([sys.executable, "-I", "-B", str(service), "--name", name, "--value-file", str(state / "a.txt"), "--ready-file", str(ready_a), "--release-file", str(release_a)], env=service_env)
    b = None
    try:
        wait_for(ready_a)
        b = subprocess.Popen([sys.executable, "-I", "-B", str(service), "--name", name, "--value-file", str(state / "b.txt"), "--ready-file", str(ready_b)], env=service_env)
        wait_for(ready_b)
        owner_a = ready_a.read_text(encoding="utf-8").splitlines()[0]
        owner_b = ready_b.read_text(encoding="utf-8").splitlines()[0]
        if not args.control:
            release_a.touch()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline and owner(address, busctl, name) != owner_b:
                time.sleep(0.02)
            if owner(address, busctl, name) != owner_b:
                raise TimeoutError("queued service did not acquire the well-known name")
        manifest = {"name": name, "owners": {"a": owner_a, "b": owner_b}, "selected": "a" if args.control else "b", "address": address}
        manifest_path = state / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        environment = os.environ.copy()
        environment.update({"RELEASE_DBUS_ADDRESS": address, "RELEASE_DBUS_MANIFEST": str(manifest_path), "RELEASE_BUSCTL": busctl})
        result = subprocess.run(command, cwd=project, env=environment)
        return result.returncode
    finally:
        for process in (b, a):
            if process and process.poll() is None:
                process.terminate()
        for process in (b, a):
            if process:
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        if bus.poll() is None:
            os.killpg(bus.pid, signal.SIGTERM)
            try:
                bus.wait(timeout=2)
            except subprocess.TimeoutExpired:
                os.killpg(bus.pid, signal.SIGKILL)
                bus.wait()


if __name__ == "__main__":
    sys.exit(main())
