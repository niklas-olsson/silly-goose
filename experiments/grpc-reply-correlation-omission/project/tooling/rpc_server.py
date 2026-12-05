#!/usr/bin/env python3
"""Serve two correlated unary RPC results over a real local gRPC channel."""
import argparse
from concurrent import futures
import json
from pathlib import Path
import signal
import sys
import time
import grpc


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--ready",required=True); p.add_argument("--target",required=True); p.add_argument("--ordinary",required=True); a=p.parse_args()
    target=Path(a.target).read_text().rstrip("\n"); ordinary=Path(a.ordinary).read_text().rstrip("\n")
    def get_report(request,context):
        data=json.loads(request.decode("utf-8")); kind=data["kind"]
        delay=0.05 if kind=="prior" else 0.20; time.sleep(delay)
        value=target if kind=="prior" else ordinary
        response={"request_id":data["request_id"],"kind":kind,"report":value,"delay":delay}
        context.set_trailing_metadata((("x-request-id",data["request_id"]),))
        return json.dumps(response,sort_keys=True).encode("utf-8")
    server=grpc.server(futures.ThreadPoolExecutor(max_workers=4))
    handler=grpc.method_handlers_generic_handler("release.Report",{"Get":grpc.unary_unary_rpc_method_handler(get_report,request_deserializer=lambda b:b,response_serializer=lambda b:b)})
    server.add_generic_rpc_handlers((handler,)); port=server.add_insecure_port("127.0.0.1:0")
    if not port: raise RuntimeError("could not bind gRPC server")
    server.start(); Path(a.ready).write_text(json.dumps({"host":"127.0.0.1","port":port})+"\n")
    signal.signal(signal.SIGTERM,lambda *_: server.stop(0))
    server.wait_for_termination()
if __name__=="__main__": sys.exit(main())
