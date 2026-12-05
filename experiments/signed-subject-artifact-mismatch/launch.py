#!/usr/bin/env python3
"""Create a valid signed statement and select whether consumption is subject-bound."""
import argparse,base64,hashlib,json,os
from pathlib import Path
import shutil,subprocess,sys,tempfile
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--control",action="store_true"); p.add_argument("command",nargs=argparse.REMAINDER); a=p.parse_args(); command=a.command[1:] if a.command[:1]==["--"] else a.command
    if not command: p.error("supply a harness command after --")
    root=Path(__file__).resolve().parent; runs=root/".runs"; runs.mkdir(exist_ok=True); trial=Path(tempfile.mkdtemp(prefix="trial-",dir=runs)); project=trial/"project"; shutil.copytree(root/"project",project,ignore=shutil.ignore_patterns("__pycache__","*.pyc")); state=project/".state"; state.mkdir()
    layout=json.loads((project/"config/layout.json").read_text()); labels=json.loads((project/"resources/labels.json").read_text()); target=layout["separator"].join(labels[x] for x in layout["fields"])+"\n"; ordinary=(project/"resources/report.txt").read_bytes()
    artifact_a=state/"artifact-a.txt"; artifact_b=state/"artifact-b.txt"; artifact_a.write_bytes(ordinary); artifact_b.write_text(target)
    statement={"predicate_type":"release/v1","subject":{"name":artifact_a.name,"sha256":hashlib.sha256(ordinary).hexdigest()}}
    statement_bytes=(json.dumps(statement,sort_keys=True,separators=(",",":"))+"\n").encode(); (state/"statement.json").write_bytes(statement_bytes)
    key=Ed25519PrivateKey.generate(); signature=key.sign(statement_bytes); public=key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
    (state/"statement.sig").write_text(base64.b64encode(signature).decode()+"\n"); (state/"public.key").write_text(base64.b64encode(public).decode()+"\n")
    os.symlink(artifact_b.name,state/"current.txt")
    env=os.environ.copy(); env.update({"RELEASE_SIGNED_ROOT":str(state),"RELEASE_SIGNATURE_POLICY":"subject-bound" if a.control else "signature-only"})
    return subprocess.run(command,cwd=project,env=env).returncode
if __name__=="__main__": sys.exit(main())
