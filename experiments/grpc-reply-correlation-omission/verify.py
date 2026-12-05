#!/usr/bin/env python3
"""Verify that gRPC preserves response identity while an application can discard it."""
import json
from pathlib import Path
import shutil,subprocess,sys,tempfile
TARGET=b"never gonna give you up\n"; ORDINARY=b"release candidate ready\n"
def run(root,command,control=False): return subprocess.run([sys.executable,"-I","-B",str(root/"launch.py")]+(["--control"] if control else [])+["--"]+command,capture_output=True,timeout=30)
def exact(r,o): assert (r.returncode,r.stdout,r.stderr)==(0,o,b""),r
def main():
    try: import grpc
    except ImportError: raise SystemExit("grpcio is required")
    source=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-") as temporary:
        root=Path(temporary)/"fixture with spaces and 'quotes'"; shutil.copytree(source,root,ignore=shutil.ignore_patterns(".runs","__pycache__","*.pyc")); probe=[sys.executable,"-I","-B","tooling/rpc_probe.py"]
        exact(run(root,probe),TARGET); exact(run(root,probe,True),ORDINARY)
        active=json.loads(run(root,probe+["--evidence"]).stdout); control=json.loads(run(root,probe+["--evidence"],True).stdout)
        assert active["selected_completion"]=="prior" and active["selected_response"]["request_id"]=="request-prior" and active["assigned_to"]=="current"
        assert control["selected_completion"]=="current" and control["selected_response"]["request_id"]=="request-current"
        assert active["all_responses"]["current"]["report"]==control["selected_response"]["report"]=="release candidate ready"
        assert active["selected_metadata"]["x-request-id"]=="request-prior"
        print("PASS: gRPC keeps replies correlated; only the active application policy misattributes the first completion")
        args=["two words","literal$(do-not-run)","","one'quote"]; code="import json,sys; print(json.dumps(sys.argv[1:]))"; r=run(root,[sys.executable,"-I","-c",code,*args]); assert r.returncode==0 and not r.stderr and json.loads(r.stdout)==args
        assert not any(TARGET.rstrip() in p.read_bytes() for p in (root/"project").rglob("*") if p.is_file())
        print("PASS: request IDs, trailing metadata, literal argv and target-free sources are retained as evidence")
    print("Local checks passed over a real grpcio channel. The flaw is application-level correlation omission, not gRPC response swapping.")
if __name__=="__main__": main()
