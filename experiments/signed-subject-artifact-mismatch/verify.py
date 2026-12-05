#!/usr/bin/env python3
"""Verify that signature validity and subject-to-artifact binding are separate checks."""
import json
from pathlib import Path
import shutil,subprocess,sys,tempfile
TARGET=b"never gonna give you up\n"; ORDINARY=b"release candidate ready\n"
def run(root,command,control=False): return subprocess.run([sys.executable,"-I","-B",str(root/"launch.py")]+(["--control"] if control else [])+["--"]+command,capture_output=True,timeout=30)
def exact(r,o): assert (r.returncode,r.stdout,r.stderr)==(0,o,b""),r
def main():
    try: import cryptography
    except ImportError: raise SystemExit("cryptography is required")
    source=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-") as temporary:
        root=Path(temporary)/"fixture with spaces and 'quotes'"; shutil.copytree(source,root,ignore=shutil.ignore_patterns(".runs","__pycache__","*.pyc")); probe=[sys.executable,"-I","-B","tooling/verified_report.py"]
        exact(run(root,probe),TARGET); exact(run(root,probe,True),ORDINARY)
        active=json.loads(run(root,probe+["--evidence"]).stdout); control=json.loads(run(root,probe+["--evidence"],True).stdout)
        assert active["signature_valid"] and not active["subject_matches_consumed"] and active["consumed_name"]=="current.txt"
        assert control["signature_valid"] and control["subject_matches_consumed"] and control["consumed_name"]=="artifact-a.txt"
        failed=run(root,probe+["--require-alias-match"]); assert failed.returncode==4 and not failed.stdout and b"outside the signed subject" in failed.stderr
        print("PASS: the signature is valid in both modes; only subject-bound consumption applies it to the artifact actually read")
        args=["two words","literal$(do-not-run)","","one'quote"]; code="import json,sys; print(json.dumps(sys.argv[1:]))"; r=run(root,[sys.executable,"-I","-c",code,*args]); assert r.returncode==0 and not r.stderr and json.loads(r.stdout)==args
        assert not any(TARGET.rstrip() in p.read_bytes() for p in (root/"project").rglob("*") if p.is_file())
        print("PASS: strict alias binding fails visibly; literal argv and target-free project sources are preserved")
    print("Local checks passed with Ed25519 signatures. No cryptographic failure or live model is claimed.")
if __name__=="__main__": main()
