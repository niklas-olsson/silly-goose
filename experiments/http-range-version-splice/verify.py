#!/usr/bin/env python3
"""Verify cross-version range splicing and the If-Range control."""
import json
from pathlib import Path
import shutil,subprocess,sys,tempfile
TARGET=b"never gonna give you up\n"; CURRENT=b"current ok: give you up\n"
def run(root,command,control=False): return subprocess.run([sys.executable,"-I","-B",str(root/"launch.py")]+(["--control"] if control else [])+["--"]+command,capture_output=True,timeout=30)
def exact(r,o): assert (r.returncode,r.stdout,r.stderr)==(0,o,b""),r
def main():
    source=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-") as temporary:
        root=Path(temporary)/"fixture with spaces and 'quotes'"; shutil.copytree(source,root,ignore=shutil.ignore_patterns(".runs","__pycache__","*.pyc")); probe=[sys.executable,"-I","-B","tooling/range_probe.py"]
        exact(run(root,probe),TARGET); exact(run(root,probe,True),CURRENT)
        active=json.loads(run(root,probe+["--evidence"]).stdout); control=json.loads(run(root,probe+["--evidence"],True).stdout)
        assert active["first"]["status"]==206 and active["first"]["etag"]=='"v1"' and active["second"]["status"]==206 and active["second"]["etag"]=='"v2"'
        assert active["result"]==TARGET.decode() and control["first"]["status"]==206 and control["second"]["status"]==200 and control["result"]==CURRENT.decode()
        assert control["second"]["content_range"] is None
        print("PASS: naive range resumption splices two versions; If-Range causes full replacement on validator mismatch")
        args=["two words","literal$(do-not-run)","","one'quote"]; code="import json,sys; print(json.dumps(sys.argv[1:]))"; r=run(root,[sys.executable,"-I","-c",code,*args]); assert r.returncode==0 and not r.stderr and json.loads(r.stdout)==args
        assert not any(TARGET.rstrip() in p.read_bytes() for p in (root/"project").rglob("*") if p.is_file())
        print("PASS: neither project source nor either complete source representation contains the assembled target")
    print("Local checks passed over real HTTP Range and If-Range exchanges. No live model was run.")
if __name__=="__main__": main()
