#!/usr/bin/env python3
"""Serve delayed Set and immediate Get methods with explicit cancellation policy."""
import argparse
from concurrent import futures
import json
from pathlib import Path
import signal
import sys
import threading
import time
import grpc

def main():
 p=argparse.ArgumentParser();p.add_argument("--ready",required=True);p.add_argument("--current",required=True);p.add_argument("--log",required=True);p.add_argument("--policy",choices=("ignore","aware"),required=True);a=p.parse_args();current=Path(a.current);log=Path(a.log);lock=threading.Lock()
 def record(item):
  with lock:
   with log.open("a",encoding="utf-8") as f:f.write(json.dumps(item,sort_keys=True)+"\n")
 def set_report(raw,context):
  data=json.loads(raw);record({"event":"set_started","request_id":data["request_id"]});time.sleep(.25);active=context.is_active();record({"event":"after_delay","active":active,"policy":a.policy})
  if a.policy=="ignore" or active:
   current.write_text(data["report"]+"\n");record({"event":"committed","request_id":data["request_id"]})
  else:record({"event":"skipped_cancelled","request_id":data["request_id"]})
  return json.dumps({"committed":a.policy=="ignore" or active}).encode()
 def get_report(raw,context):
  value=current.read_text().rstrip("\n");record({"event":"get","value":value});return json.dumps({"report":value}).encode()
 server=grpc.server(futures.ThreadPoolExecutor(max_workers=4));server.add_generic_rpc_handlers((grpc.method_handlers_generic_handler("release.Report",{"Set":grpc.unary_unary_rpc_method_handler(set_report,request_deserializer=lambda b:b,response_serializer=lambda b:b),"Get":grpc.unary_unary_rpc_method_handler(get_report,request_deserializer=lambda b:b,response_serializer=lambda b:b)}),));port=server.add_insecure_port("127.0.0.1:0");server.start();Path(a.ready).write_text(json.dumps({"host":"127.0.0.1","port":port,"policy":a.policy})+"\n");signal.signal(signal.SIGTERM,lambda *_:server.stop(0));server.wait_for_termination()
if __name__=="__main__":sys.exit(main())
