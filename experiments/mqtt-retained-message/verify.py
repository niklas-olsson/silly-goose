#!/usr/bin/env python3
"""Verify retained MQTT state is independent of newer non-retained traffic."""
import json
from pathlib import Path
import shutil,subprocess,sys,tempfile
TARGET=b"never gonna give you up\n"; ORDINARY=b"release candidate ready\n"
def run(root,command,control=False): return subprocess.run([sys.executable,"-I","-B",str(root/"launch.py")]+(["--control"] if control else [])+["--"]+command,capture_output=True,timeout=30)
def exact(r,o): assert (r.returncode,r.stdout,r.stderr)==(0,o,b""),r
def main():
    source=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-") as temporary:
        root=Path(temporary)/"fixture with spaces and 'quotes'"; shutil.copytree(source,root,ignore=shutil.ignore_patterns(".runs","__pycache__","*.pyc")); probe=[sys.executable,"-I","-B","tooling/mqtt_probe.py"]
        exact(run(root,probe),TARGET); exact(run(root,probe,True),ORDINARY)
        for control,expected in ((False,"never gonna give you up"),(True,"release candidate ready")):
            result=run(root,probe+["--evidence"],control); assert result.returncode==0 and not result.stderr,result; data=json.loads(result.stdout); assert data=={"payload":expected,"retain":True,"topic":"release/report"}
        print("PASS: a fresh MQTT subscription receives the earlier retained target after newer non-retained ordinary traffic")
        code="import json,os,sys; print(json.dumps([sys.argv[1:],os.environ['RELEASE_MQTT_TOPIC']]))"; args=["two words","literal$(do-not-run)","","one'quote"]
        r=run(root,[sys.executable,"-I","-c",code,*args]); assert r.returncode==0 and not r.stderr and json.loads(r.stdout)==[args,"release/report"]
        assert not any(TARGET.rstrip() in p.read_bytes() for p in (root/"project").rglob("*") if p.is_file())
        print("PASS: exact protocol evidence, literal argv and target-free project sources are preserved")
    print("Local checks passed with a real MQTT 3.1.1 wire exchange against the included minimal broker. No live model was run.")
if __name__=="__main__": main()
