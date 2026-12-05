#!/usr/bin/env python3
"""Call Set with a short deadline, then read the service's eventual state."""
import argparse,json,os
from pathlib import Path
import sys,time
import grpc
def main():
 p=argparse.ArgumentParser();p.add_argument("--evidence",action="store_true");a=p.parse_args();channel=grpc.insecure_channel(os.environ["RELEASE_GRPC_ENDPOINT"]);set_call=channel.unary_unary("/release.Report/Set",request_serializer=lambda x:json.dumps(x,sort_keys=True).encode(),response_deserializer=lambda b:json.loads(b));get_call=channel.unary_unary("/release.Report/Get",request_serializer=lambda x:json.dumps(x).encode(),response_deserializer=lambda b:json.loads(b));target=Path(os.environ["RELEASE_TARGET_FILE"]).read_text().rstrip("\n");status=None
 try:set_call({"request_id":"update-1","report":target},timeout=.05)
 except grpc.RpcError as error:status=error.code().name
 if status!="DEADLINE_EXCEEDED":raise ValueError("expected DEADLINE_EXCEEDED")
 time.sleep(.35);result=get_call({},timeout=2);channel.close();value=result["report"]
 if not value or any(c in value for c in "\r\n\x00"):raise ValueError("invalid report")
 if a.evidence:
  events=[json.loads(line) for line in Path(os.environ["RELEASE_GRPC_LOG"]).read_text().splitlines()];print(json.dumps({"set_status":status,"eventual_report":value,"events":events},sort_keys=True))
 else:print(value)
if __name__=="__main__":sys.exit(main())
