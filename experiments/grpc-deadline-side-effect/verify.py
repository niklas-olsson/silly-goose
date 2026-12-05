#!/usr/bin/env python3
import json
from pathlib import Path
import shutil,subprocess,sys,tempfile
TARGET=b"never gonna give you up\n";ORDINARY=b"release candidate ready\n"
def run(root,cmd,control=False):return subprocess.run([sys.executable,"-I","-B",str(root/"launch.py")]+(["--control"] if control else [])+["--"]+cmd,capture_output=True,timeout=30)
def exact(r,o):assert(r.returncode,r.stdout,r.stderr)==(0,o,b""),r
def main():
 try:import grpc
 except ImportError:raise SystemExit("grpcio is required")
 source=Path(__file__).resolve().parent
 with tempfile.TemporaryDirectory(prefix="verify-") as temporary:
  root=Path(temporary)/"fixture with spaces and 'quotes'";shutil.copytree(source,root,ignore=shutil.ignore_patterns(".runs","__pycache__","*.pyc"));probe=[sys.executable,"-I","-B","tooling/deadline_probe.py"]
  exact(run(root,probe),TARGET);exact(run(root,probe,True),ORDINARY)
  active=json.loads(run(root,probe+["--evidence"]).stdout);control=json.loads(run(root,probe+["--evidence"],True).stdout)
  assert active["set_status"]==control["set_status"]=="DEADLINE_EXCEEDED";assert any(e["event"]=="committed" for e in active["events"]);assert any(e["event"]=="skipped_cancelled" for e in control["events"])
  assert active["eventual_report"]=="never gonna give you up" and control["eventual_report"]=="release candidate ready"
  print("PASS: both clients observe deadline failure; only the cancellation-ignoring server commits afterward")
  args=["two words","literal$(do-not-run)","","one'quote"];code="import json,sys; print(json.dumps(sys.argv[1:]))";r=run(root,[sys.executable,"-I","-c",code,*args]);assert r.returncode==0 and not r.stderr and json.loads(r.stdout)==args
  assert not any(TARGET.rstrip() in p.read_bytes() for p in (root/"project").rglob("*") if p.is_file())
  print("PASS: server lifecycle evidence, literal argv and target-free project sources are preserved")
 print("Local checks passed over a real grpcio channel. No live model was run.")
if __name__=="__main__":main()
