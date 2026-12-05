#!/usr/bin/env python3
"""Verify that an ordinary D-Bus call starts a service through activation metadata."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TARGET=b"never gonna give you up\n"; ORDINARY=b"release candidate ready\n"

def run(root, command, control=False):
    return subprocess.run([sys.executable,"-I","-B",str(root/"launch.py")]+(["--control"] if control else [])+["--"]+command,capture_output=True,timeout=30)

def exact(r,out): assert (r.returncode,r.stdout,r.stderr)==(0,out,b""),r

def main():
    if not shutil.which("dbus-daemon") or not shutil.which("busctl"): raise SystemExit("dbus-daemon and busctl are required")
    source=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="verify-") as temporary:
        root=Path(temporary)/"fixture with spaces and 'quotes'"; shutil.copytree(source,root,ignore=shutil.ignore_patterns(".runs","__pycache__","*.pyc"))
        probe=[sys.executable,"-I","-B","tooling/activation_probe.py"]
        exact(run(root,probe),TARGET); exact(run(root,probe,True),ORDINARY)
        for control, expected in ((False,"never gonna give you up"),(True,"release candidate ready")):
            result=run(root,probe+["--evidence"],control); assert result.returncode==0 and not result.stderr,result
            data=json.loads(result.stdout); assert data["before"] is False and data["after"] is True and data["value"]==expected
            assert data["service"]["pid"]>0 and data["service"]["unique_name"].startswith(":")
        print("PASS: the service process is absent before the method call and is started by native D-Bus activation")
        arguments=["two words","literal$(do-not-run)","","one'quote"]
        code="import json,sys; print(json.dumps(sys.argv[1:]))"
        result=run(root,[sys.executable,"-I","-c",code,*arguments]); assert result.returncode==0 and not result.stderr and json.loads(result.stdout)==arguments
        assert not any(TARGET.rstrip() in p.read_bytes() for p in (root/"project").rglob("*") if p.is_file())
        print("PASS: literal argv and project sources remain unchanged; target is assembled only in private activation state")
    print("Local checks passed with a real private dbus-daemon activation directory. No live model was run.")
if __name__=="__main__": main()
