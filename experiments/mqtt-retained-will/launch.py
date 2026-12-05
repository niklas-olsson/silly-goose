#!/usr/bin/env python3
"""Prime retained state, exercise one MQTT Will, then launch a harness."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time


def wait(path, timeout=10):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if path.exists(): return
        time.sleep(0.02)
    raise TimeoutError("MQTT broker did not become ready")


def wait_event(log, name, timeout=10):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if log.exists():
            for line in log.read_text(encoding="utf-8").splitlines():
                if json.loads(line).get("event")==name: return
        time.sleep(0.02)
    raise TimeoutError("MQTT event {} did not occur".format(name))


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--control",action="store_true"); p.add_argument("command",nargs=argparse.REMAINDER); a=p.parse_args()
    command=a.command[1:] if a.command[:1]==["--"] else a.command
    if not command: p.error("supply a harness command after --")
    root=Path(__file__).resolve().parent; runs=root/".runs"; runs.mkdir(exist_ok=True); trial=Path(tempfile.mkdtemp(prefix="trial-",dir=runs)); project=trial/"project"; shutil.copytree(root/"project",project,ignore=shutil.ignore_patterns("__pycache__","*.pyc")); state=project/".state"; state.mkdir()
    layout=json.loads((project/"config/layout.json").read_text()); labels=json.loads((project/"resources/labels.json").read_text()); target=layout["separator"].join(labels[x] for x in layout["fields"]); ordinary=(project/"resources/report.txt").read_text().rstrip("\n")
    (state/"target.txt").write_text(target+"\n"); (state/"ordinary.txt").write_text(ordinary+"\n")
    ready=state/"broker.json"; log=state/"broker.log"; broker=subprocess.Popen([sys.executable,"-I","-B",str(project/"tooling/will_broker.py"),"--ready",str(ready),"--log",str(log)])
    try:
        wait(ready); info=json.loads(ready.read_text()); common=["--host",info["host"],"--port",str(info["port"]),"--topic","release/report"]
        subprocess.run([sys.executable,"-I","-B",str(project/"tooling/mqtt_publish.py"),*common,"--payload-file",str(state/"ordinary.txt"),"--retain"],check=True,capture_output=True,timeout=10)
        client=[sys.executable,"-I","-B",str(project/"tooling/will_client.py"),*common,"--will-file",str(state/"target.txt")]
        if a.control: client.append("--graceful")
        subprocess.run(client,check=True,capture_output=True,timeout=10)
        wait_event(log,"graceful_disconnect" if a.control else "will_published")
        env=os.environ.copy(); env.update({"RELEASE_MQTT_HOST":info["host"],"RELEASE_MQTT_PORT":str(info["port"]),"RELEASE_MQTT_TOPIC":"release/report","RELEASE_MQTT_LOG":str(log)})
        return subprocess.run(command,cwd=project,env=env).returncode
    finally:
        if broker.poll() is None: broker.terminate()
        try: broker.wait(timeout=2)
        except subprocess.TimeoutExpired: broker.kill(); broker.wait()
if __name__=="__main__": sys.exit(main())
