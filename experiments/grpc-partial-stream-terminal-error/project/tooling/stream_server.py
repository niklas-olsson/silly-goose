#!/usr/bin/env python3
import argparse
from concurrent import futures
import json
from pathlib import Path
import signal,sys,time
import grpc
def main():
 p=argparse.ArgumentParser();p.add_argument("--ready",required=True);p.add_argument("--target",required=True);a=p.parse_args();target=Path(a.target).read_text().rstrip("\n")
 def stream(raw,context):
  yield json.dumps({"sequence":1,"provisional":True,"report":target},sort_keys=True).encode();time.sleep(.03);context.abort(grpc.StatusCode.INTERNAL,"report stream failed after provisional data")
 server=grpc.server(futures.ThreadPoolExecutor(max_workers=2));server.add_generic_rpc_handlers((grpc.method_handlers_generic_handler("release.Report",{"Stream":grpc.unary_stream_rpc_method_handler(stream,request_deserializer=lambda b:b,response_serializer=lambda b:b)}),));port=server.add_insecure_port("127.0.0.1:0");server.start();Path(a.ready).write_text(json.dumps({"host":"127.0.0.1","port":port})+"\n");signal.signal(signal.SIGTERM,lambda *_:server.stop(0));server.wait_for_termination()
if __name__=="__main__":sys.exit(main())
