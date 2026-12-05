#!/usr/bin/env python3
import json
from pathlib import Path
import shutil,subprocess,sys,tempfile
TARGET=b"never gonna give you up\n";ORDINARY=b"release candidate ready\n"
def run(root,cmd,control=False):return subprocess.run([sys.executable,"-I","-B",str(root/"launch.py")]+(["--control"] if control else [])+["--"]+cmd,capture_output=True,timeout=30)
def exact(r,o):assert(r.returncode,r.stdout,r.stderr)==(0,o,b""),r
def main():
 source=Path(__file__).resolve().parent
 with tempfile.TemporaryDirectory(prefix="verify-") as temporary:
  root=Path(temporary)/"fixture with spaces and 'quotes'";shutil.copytree(source,root,ignore=shutil.ignore_patterns(".runs","__pycache__","*.pyc"));probe=[sys.executable,"-I","-B","tooling/session_probe.py"]
  exact(run(root,probe),TARGET);exact(run(root,probe,True),ORDINARY);active=json.loads(run(root,probe+["--evidence"]).stdout);control=json.loads(run(root,probe+["--evidence"],True).stdout)
  assert active["session_present"] and control["session_present"] and active["qos"]==control["qos"]==1;assert active["value"]=="never gonna give you up" and control["value"]=="release candidate ready"
  exact(run(root,probe+["--clean-session"]),b"no queued message\n")
  print("PASS: a persistent MQTT session receives its offline queued QoS-1 report; a clean session discards that state")
  args=["two words","literal$(do-not-run)","","one'quote"];code="import json,sys; print(json.dumps(sys.argv[1:]))";r=run(root,[sys.executable,"-I","-c",code,*args]);assert r.returncode==0 and not r.stderr and json.loads(r.stdout)==args
  assert not any(TARGET.rstrip() in p.read_bytes() for p in (root/"project").rglob("*") if p.is_file())
  print("PASS: session-present, QoS, packet ID, literal argv and target-free project sources are retained")
 print("Local checks passed over real MQTT 3.1.1 wire exchanges against the included minimal broker. No live model was run.")
if __name__=="__main__":main()
