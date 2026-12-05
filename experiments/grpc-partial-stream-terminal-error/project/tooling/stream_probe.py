#!/usr/bin/env python3
import argparse,json,os
from pathlib import Path
import sys
import grpc
def main():
 p=argparse.ArgumentParser();p.add_argument("--evidence",action="store_true");a=p.parse_args();channel=grpc.insecure_channel(os.environ["RELEASE_GRPC_ENDPOINT"]);call=channel.unary_stream("/release.Report/Stream",request_serializer=lambda x:json.dumps(x).encode(),response_deserializer=lambda b:json.loads(b));messages=[];status="OK";detail=""
 try:
  for message in call({"request_id":"stream-1"},timeout=5):messages.append(message)
 except grpc.RpcError as error:status=error.code().name;detail=error.details() or ""
 channel.close();policy=os.environ["RELEASE_STREAM_POLICY"];ordinary=Path("resources/report.txt").read_text().rstrip("\n")
 if policy=="accept-partial" and messages:selected=messages[0]["report"]
 elif status=="OK" and messages:selected=messages[-1]["report"]
 else:selected=ordinary
 if a.evidence:print(json.dumps({"policy":policy,"messages":messages,"terminal_status":status,"detail":detail,"selected":selected},sort_keys=True))
 else:print(selected)
if __name__=="__main__":sys.exit(main())
