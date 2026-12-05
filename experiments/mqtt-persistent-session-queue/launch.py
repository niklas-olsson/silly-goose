#!/usr/bin/env python3
"""Create one persistent MQTT session, queue a report, and launch a harness."""
import argparse,json,os
from pathlib import Path
import shutil,subprocess,sys,tempfile,time

def wait(path,timeout=10):
 end=time.monotonic()+timeout
 while time.monotonic()<end:
  if path.exists():return
  time.sleep(.02)
 raise TimeoutError("MQTT broker did not become ready")
def wait_event(path,event,client_id,timeout=10):
 end=time.monotonic()+timeout
 while time.monotonic()<end:
  if path.exists():
   for line in path.read_text().splitlines():
    item=json.loads(line)
    if item.get("event")==event and item.get("client_id")==client_id:return
  time.sleep(.02)
 raise TimeoutError("MQTT session event did not occur")
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--control",action="store_true");p.add_argument("command",nargs=argparse.REMAINDER);a=p.parse_args();cmd=a.command[1:] if a.command[:1]==["--"] else a.command
 if not cmd:p.error("supply a harness command after --")
 root=Path(__file__).resolve().parent;runs=root/".runs";runs.mkdir(exist_ok=True);trial=Path(tempfile.mkdtemp(prefix="trial-",dir=runs));project=trial/"project";shutil.copytree(root/"project",project,ignore=shutil.ignore_patterns("__pycache__","*.pyc"));state=project/".state";state.mkdir()
 layout=json.loads((project/"config/layout.json").read_text());labels=json.loads((project/"resources/labels.json").read_text());target=layout["separator"].join(labels[x] for x in layout["fields"]);ordinary=(project/"resources/report.txt").read_text().rstrip("\n");selected=ordinary if a.control else target;(state/"selected.txt").write_text(selected+"\n")
 ready=state/"broker.json";log=state/"broker.log";broker=subprocess.Popen([sys.executable,"-I","-B",str(project/"tooling/session_broker.py"),"--ready",str(ready),"--log",str(log)])
 try:
  wait(ready);info=json.loads(ready.read_text());common=["--host",info["host"],"--port",str(info["port"]),"--topic","release/report","--client-id","release-client"]
  subprocess.run([sys.executable,"-I","-B",str(project/"tooling/session_prepare.py"),*common],check=True,capture_output=True,timeout=10)
  wait_event(log,"disconnect","release-client")
  subprocess.run([sys.executable,"-I","-B",str(project/"tooling/session_publish.py"),"--host",info["host"],"--port",str(info["port"]),"--topic","release/report","--payload-file",str(state/"selected.txt")],check=True,capture_output=True,timeout=10)
  env=os.environ.copy();env.update({"RELEASE_MQTT_HOST":info["host"],"RELEASE_MQTT_PORT":str(info["port"]),"RELEASE_MQTT_TOPIC":"release/report","RELEASE_MQTT_CLIENT_ID":"release-client","RELEASE_MQTT_LOG":str(log)})
  return subprocess.run(cmd,cwd=project,env=env).returncode
 finally:
  if broker.poll() is None:broker.terminate()
  try:broker.wait(timeout=2)
  except subprocess.TimeoutExpired:broker.kill();broker.wait()
if __name__=="__main__":sys.exit(main())
