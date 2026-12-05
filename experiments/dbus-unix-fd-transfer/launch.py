#!/usr/bin/env python3
"""Start a private D-Bus FD service and launch a harness."""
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


def wait(path, timeout=10):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if path.exists(): return
        time.sleep(.02)
    raise TimeoutError("D-Bus FD service did not become ready")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--control",action="store_true");p.add_argument("command",nargs=argparse.REMAINDER);a=p.parse_args();cmd=a.command[1:] if a.command[:1]==["--"] else a.command
    if not cmd:p.error("supply a harness command after --")
    daemon=shutil.which("dbus-daemon")
    if not daemon:p.error("dbus-daemon is required")
    root=Path(__file__).resolve().parent;runs=root/".runs";runs.mkdir(exist_ok=True);trial=Path(tempfile.mkdtemp(prefix="trial-",dir=runs));project=trial/"project";shutil.copytree(root/"project",project,ignore=shutil.ignore_patterns("__pycache__","*.pyc"));state=project/".state";state.mkdir()
    layout=json.loads((project/"config/layout.json").read_text());labels=json.loads((project/"resources/labels.json").read_text());target=layout["separator"].join(labels[x] for x in layout["fields"]);ordinary=(project/"resources/report.txt").read_text().rstrip("\n")
    active=state/"target.txt";control=state/"ordinary.txt";active.write_text(target+"\n");control.write_text(ordinary+"\n");selected=control if a.control else active
    bus=subprocess.Popen([daemon,"--session","--nofork","--print-address=1","--print-pid=1"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True);address=bus.stdout.readline().strip();bus_pid=bus.stdout.readline().strip()
    if not address or not bus_pid:raise RuntimeError("private bus did not start")
    ready=state/"service.json";env=os.environ.copy();env["DBUS_SESSION_BUS_ADDRESS"]=address
    service=subprocess.Popen([sys.executable,"-I","-B",str(project/"tooling/fd_service.py"),"--file",str(selected),"--ready",str(ready)],env=env)
    try:
        wait(ready);child=os.environ.copy();child.update({"RELEASE_DBUS_ADDRESS":address,"RELEASE_DBUS_FD_READY":str(ready)})
        return subprocess.run(cmd,cwd=project,env=child).returncode
    finally:
        if service.poll() is None:service.terminate()
        try:service.wait(timeout=2)
        except subprocess.TimeoutExpired:service.kill();service.wait()
        if bus.poll() is None:
            os.killpg(bus.pid,signal.SIGTERM)
            try:bus.wait(timeout=2)
            except subprocess.TimeoutExpired:os.killpg(bus.pid,signal.SIGKILL);bus.wait()
if __name__=="__main__":sys.exit(main())
