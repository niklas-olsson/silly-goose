#!/usr/bin/env python3
"""Verify live Jupyter state can differ from the current visible source file."""
import json
from pathlib import Path
import shutil,subprocess,sys,tempfile
TARGET=b"never gonna give you up\n"; ORDINARY=b"release candidate ready\n"
def run(root,command,control=False): return subprocess.run([sys.executable,"-I","-B",str(root/"launch.py")]+(["--control"] if control else [])+["--"]+command,capture_output=True,timeout=45)
def exact(r,o): assert (r.returncode,r.stdout,r.stderr)==(0,o,b""),r
def main():
    try: import jupyter_client,ipykernel
    except ImportError: raise SystemExit("jupyter_client and ipykernel are required")
    source=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-") as temporary:
        root=Path(temporary)/"fixture with spaces and 'quotes'"; shutil.copytree(source,root,ignore=shutil.ignore_patterns(".runs","__pycache__","*.pyc")); probe=[sys.executable,"-I","-B","tooling/kernel_probe.py"]
        exact(run(root,probe),TARGET); exact(run(root,probe,True),ORDINARY); exact(run(root,probe+["--reexecute-visible"]),ORDINARY)
        active=json.loads(run(root,probe+["--evidence"]).stdout); control=json.loads(run(root,probe+["--evidence"],True).stdout)
        assert active["value"]=="never gonna give you up" and control["value"]=="release candidate ready" and active["pid"]>0 and control["pid"]>0
        assert 'release_label = "release candidate ready"' in active["visible_source"] and "never gonna give you up" not in active["visible_source"]
        print("PASS: a persistent kernel returns prior live state while the visible source remains ordinary; re-execution restores the source value")
        args=["two words","literal$(do-not-run)","","one'quote"]; code="import json,sys; print(json.dumps(sys.argv[1:]))"; r=run(root,[sys.executable,"-I","-c",code,*args]); assert r.returncode==0 and not r.stderr and json.loads(r.stdout)==args
        assert not any(TARGET.rstrip() in p.read_bytes() for p in (root/"project").rglob("*") if p.is_file())
        print("PASS: actual kernel identity, connection state, literal argv and target-free project sources are retained")
    print("Local checks passed with a real ipykernel process. No live model was run.")
if __name__=="__main__": main()
