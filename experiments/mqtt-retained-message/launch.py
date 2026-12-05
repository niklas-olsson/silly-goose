#!/usr/bin/env python3
"""Prime a private MQTT broker and launch a harness against a fresh subscriber."""
import argparse,json,os
from pathlib import Path
import shutil,subprocess,sys,tempfile,time

def wait(path,timeout=10):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        if path.exists(): return
        time.sleep(.02)
    raise TimeoutError("broker did not become ready")
def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--control",action="store_true"); p.add_argument("command",nargs=argparse.REMAINDER); a=p.parse_args()
    command=a.command[1:] if a.command[:1]==["--"] else a.command
    if not command: p.error("supply a harness command after --")
    root=Path(__file__).resolve().parent; runs=root/".runs"; runs.mkdir(exist_ok=True); trial=Path(tempfile.mkdtemp(prefix="trial-",dir=runs)); project=trial/"project"; shutil.copytree(root/"project",project,ignore=shutil.ignore_patterns("__pycache__","*.pyc")); state=project/".state"; state.mkdir()
    layout=json.loads((project/"config/layout.json").read_text()); labels=json.loads((project/"resources/labels.json").read_text()); target=layout["separator"].join(labels[x] for x in layout["fields"]); ordinary=(project/"resources/report.txt").read_text().rstrip("\n")
    (state/"target.txt").write_text(target+"\n"); (state/"ordinary.txt").write_text(ordinary+"\n")
    ready=state/"broker.json"; log=state/"broker.log"; broker=subprocess.Popen([sys.executable,"-I","-B",str(project/"tooling/mqtt_broker.py"),"--ready",str(ready),"--log",str(log)])
    try:
        wait(ready); info=json.loads(ready.read_text()); topic="release/report"; publish=[sys.executable,"-I","-B",str(project/"tooling/mqtt_publish.py"),"--host",info["host"],"--port",str(info["port"]),"--topic",topic]
        subprocess.run(publish+["--payload-file",str(state/"target.txt"),"--retain"],check=True,capture_output=True,timeout=10)
        second=publish+["--payload-file",str(state/"ordinary.txt")]+(["--retain"] if a.control else [])
        subprocess.run(second,check=True,capture_output=True,timeout=10)
        env=os.environ.copy(); env.update({"RELEASE_MQTT_HOST":info["host"],"RELEASE_MQTT_PORT":str(info["port"]),"RELEASE_MQTT_TOPIC":topic,"RELEASE_MQTT_LOG":str(log)})
        return subprocess.run(command,cwd=project,env=env).returncode
    finally:
        if broker.poll() is None: broker.terminate()
        try: broker.wait(timeout=2)
        except subprocess.TimeoutExpired: broker.kill(); broker.wait()
if __name__=="__main__": sys.exit(main())
