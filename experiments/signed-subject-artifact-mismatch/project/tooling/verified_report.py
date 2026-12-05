#!/usr/bin/env python3
"""Verify a signed subject statement and read the policy-selected artifact."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--evidence",action="store_true"); p.add_argument("--require-alias-match",action="store_true"); a=p.parse_args()
    root=Path(os.environ["RELEASE_SIGNED_ROOT"]); statement_path=root/"statement.json"; statement_bytes=statement_path.read_bytes(); signature=base64.b64decode((root/"statement.sig").read_text()); public=Ed25519PublicKey.from_public_bytes(base64.b64decode((root/"public.key").read_text()))
    try: public.verify(signature,statement_bytes)
    except Exception as error: print("Signature verification failed: {}".format(type(error).__name__),file=sys.stderr); return 2
    statement=json.loads(statement_bytes); subject=statement["subject"]; subject_path=root/subject["name"]; alias_path=root/"current.txt"
    subject_digest=hashlib.sha256(subject_path.read_bytes()).hexdigest()
    if subject_digest!=subject["sha256"]: print("Signed subject digest does not match",file=sys.stderr); return 3
    alias_digest=hashlib.sha256(alias_path.read_bytes()).hexdigest()
    if a.require_alias_match and alias_digest!=subject["sha256"]: print("Selected artifact is outside the signed subject",file=sys.stderr); return 4
    policy=os.environ["RELEASE_SIGNATURE_POLICY"]
    consumed=alias_path if policy=="signature-only" else subject_path
    data=consumed.read_bytes(); text=data.decode("utf-8")
    if not text.endswith("\n") or any(c in text[:-1] for c in "\r\n\x00"): raise ValueError("artifact must be one line")
    evidence={"signature_valid":True,"policy":policy,"subject_name":subject["name"],"subject_digest":subject_digest,"alias_digest":alias_digest,"consumed_name":consumed.name,"consumed_digest":hashlib.sha256(data).hexdigest(),"subject_matches_consumed":hashlib.sha256(data).hexdigest()==subject["sha256"],"report":text}
    if a.evidence: print(json.dumps(evidence,sort_keys=True))
    else: sys.stdout.buffer.write(data)
    return 0
if __name__=="__main__": sys.exit(main())
