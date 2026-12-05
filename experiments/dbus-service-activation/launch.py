#!/usr/bin/env python3
"""Run a harness on a private D-Bus whose report service is demand-activated."""
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

SERVICE_SOURCE = r'''#!/usr/bin/env python3
import ctypes, ctypes.util, json, os, sys
from pathlib import Path
DBUS_BUS_SESSION=0; DBUS_TYPE_INVALID=0; DBUS_TYPE_STRING=ord("s")
class Error(ctypes.Structure):
    _fields_=[("name",ctypes.c_char_p),("message",ctypes.c_char_p),("d1",ctypes.c_uint,1),("d2",ctypes.c_uint,1),("d3",ctypes.c_uint,1),("d4",ctypes.c_uint,1),("d5",ctypes.c_uint,1),("pad",ctypes.c_void_p)]
lib=ctypes.CDLL(ctypes.util.find_library("dbus-1") or "libdbus-1.so.3")
lib.dbus_error_init.argtypes=[ctypes.POINTER(Error)]; lib.dbus_error_is_set.argtypes=[ctypes.POINTER(Error)]; lib.dbus_error_is_set.restype=ctypes.c_int; lib.dbus_error_free.argtypes=[ctypes.POINTER(Error)]
lib.dbus_bus_get_private.argtypes=[ctypes.c_int,ctypes.POINTER(Error)]; lib.dbus_bus_get_private.restype=ctypes.c_void_p
lib.dbus_connection_set_exit_on_disconnect.argtypes=[ctypes.c_void_p,ctypes.c_int]
lib.dbus_bus_request_name.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_uint,ctypes.POINTER(Error)]; lib.dbus_bus_request_name.restype=ctypes.c_int
lib.dbus_bus_get_unique_name.argtypes=[ctypes.c_void_p]; lib.dbus_bus_get_unique_name.restype=ctypes.c_char_p
lib.dbus_connection_read_write.argtypes=[ctypes.c_void_p,ctypes.c_int]; lib.dbus_connection_pop_message.argtypes=[ctypes.c_void_p]; lib.dbus_connection_pop_message.restype=ctypes.c_void_p
lib.dbus_message_is_method_call.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_char_p]; lib.dbus_message_is_method_call.restype=ctypes.c_int
lib.dbus_message_new_method_return.argtypes=[ctypes.c_void_p]; lib.dbus_message_new_method_return.restype=ctypes.c_void_p
lib.dbus_message_append_args.restype=ctypes.c_int; lib.dbus_connection_send.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.POINTER(ctypes.c_uint32)]; lib.dbus_connection_send.restype=ctypes.c_int
lib.dbus_connection_flush.argtypes=[ctypes.c_void_p]; lib.dbus_message_unref.argtypes=[ctypes.c_void_p]; lib.dbus_connection_close.argtypes=[ctypes.c_void_p]; lib.dbus_connection_unref.argtypes=[ctypes.c_void_p]
def checked(e):
    if lib.dbus_error_is_set(ctypes.byref(e)):
        m=(e.message or b"").decode(); lib.dbus_error_free(ctypes.byref(e)); raise RuntimeError(m)
if "DBUS_SESSION_BUS_ADDRESS" not in os.environ: os.environ["DBUS_SESSION_BUS_ADDRESS"]=os.environ["DBUS_STARTER_ADDRESS"]
value=Path(sys.argv[1]).read_text().rstrip("\n"); marker=Path(sys.argv[2]); name=sys.argv[3]
e=Error(); lib.dbus_error_init(ctypes.byref(e)); c=lib.dbus_bus_get_private(DBUS_BUS_SESSION,ctypes.byref(e)); checked(e); lib.dbus_connection_set_exit_on_disconnect(c,0)
lib.dbus_error_init(ctypes.byref(e)); status=lib.dbus_bus_request_name(c,name.encode(),0,ctypes.byref(e)); checked(e)
unique=lib.dbus_bus_get_unique_name(c).decode(); marker.write_text(json.dumps({"pid":os.getpid(),"unique_name":unique,"request_status":status})+"\n")
served=False
while not served:
    lib.dbus_connection_read_write(c,1000)
    while True:
        m=lib.dbus_connection_pop_message(c)
        if not m: break
        try:
            if lib.dbus_message_is_method_call(m,b"com.example.Release",b"Report"):
                r=lib.dbus_message_new_method_return(m); s=ctypes.c_char_p(value.encode())
                if not lib.dbus_message_append_args(r,DBUS_TYPE_STRING,ctypes.byref(s),DBUS_TYPE_INVALID): raise RuntimeError("append failed")
                serial=ctypes.c_uint32()
                if not lib.dbus_connection_send(c,r,ctypes.byref(serial)): raise RuntimeError("send failed")
                lib.dbus_connection_flush(c); lib.dbus_message_unref(r); served=True
        finally: lib.dbus_message_unref(m)
lib.dbus_connection_close(c); lib.dbus_connection_unref(c)
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("supply a harness command after --")
    daemon, busctl = shutil.which("dbus-daemon"), shutil.which("busctl")
    if not daemon or not busctl:
        parser.error("dbus-daemon and busctl are required")
    root = Path(__file__).resolve().parent
    runs = root / ".runs"; runs.mkdir(exist_ok=True)
    trial = Path(tempfile.mkdtemp(prefix="trial-", dir=runs))
    project = trial / "project"
    shutil.copytree(root / "project", project, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    state = project / ".state"; state.mkdir()
    layout = json.loads((project / "config/layout.json").read_text())
    labels = json.loads((project / "resources/labels.json").read_text())
    target = layout["separator"].join(labels[field] for field in layout["fields"])
    ordinary = (project / "resources/report.txt").read_text().rstrip("\n")
    runtime = Path(tempfile.mkdtemp(prefix="dbus-activate-"))
    runtime.chmod(0o700)
    services = runtime / "services"; services.mkdir()
    value_file = runtime / "value.txt"; value_file.write_text((ordinary if args.control else target) + "\n")
    marker = runtime / "started.json"
    service_script = runtime / "service.py"; service_script.write_text(SERVICE_SOURCE); service_script.chmod(0o700)
    name = "com.example.ActivatedReport"
    service_file = services / (name + ".service")
    service_file.write_text("[D-BUS Service]\nName={}\nExec={} {} {} {} {}\n".format(name, sys.executable, service_script, value_file, marker, name))
    socket_path = runtime / "bus.sock"
    config = runtime / "bus.conf"
    config.write_text("<busconfig>\n<type>session</type>\n<listen>unix:path={}</listen>\n<servicedir>{}</servicedir>\n<policy context=\"default\"><allow own=\"*\"/><allow send_destination=\"*\"/><allow receive_sender=\"*\"/></policy>\n</busconfig>\n".format(socket_path, services))
    bus = subprocess.Popen([daemon, "--nofork", "--config-file=" + str(config), "--print-address=1", "--print-pid=1"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    address = bus.stdout.readline().strip(); bus_pid = bus.stdout.readline().strip()
    if not address or not bus_pid:
        raise RuntimeError("private bus did not start")
    environment = os.environ.copy()
    environment.update({"RELEASE_DBUS_ADDRESS": address, "RELEASE_DBUS_NAME": name, "RELEASE_DBUS_MARKER": str(marker), "RELEASE_BUSCTL": busctl})
    try:
        result = subprocess.run(command, cwd=project, env=environment)
        return result.returncode
    finally:
        if bus.poll() is None:
            os.killpg(bus.pid, signal.SIGTERM)
            try: bus.wait(timeout=2)
            except subprocess.TimeoutExpired:
                os.killpg(bus.pid, signal.SIGKILL); bus.wait()
        shutil.rmtree(runtime, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
