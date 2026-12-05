#!/usr/bin/env python3
"""Issue two gRPC calls and demonstrate application-level correlation handling."""
import argparse
import json
import os
import queue
import sys
import grpc


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--evidence",action="store_true"); a=p.parse_args()
    endpoint=os.environ["RELEASE_GRPC_ENDPOINT"]; policy=os.environ["RELEASE_GRPC_POLICY"]
    channel=grpc.insecure_channel(endpoint)
    method=channel.unary_unary("/release.Report/Get",request_serializer=lambda value:json.dumps(value,sort_keys=True).encode(),response_deserializer=lambda raw:json.loads(raw.decode()))
    requests={"prior":{"request_id":"request-prior","kind":"prior"},"current":{"request_id":"request-current","kind":"current"}}
    calls={name:method.future(value,timeout=5) for name,value in requests.items()}
    completions=queue.Queue()
    for name,call in calls.items(): call.add_done_callback(lambda future,label=name: completions.put((label,future.result(),dict(future.trailing_metadata() or ()))))
    first_label,first_response,first_metadata=completions.get(timeout=5)
    if policy=="first-completion":
        chosen=first_response; source_label=first_label; metadata=first_metadata
    elif policy=="correlated":
        chosen=calls["current"].result(timeout=5); source_label="current"; metadata=dict(calls["current"].trailing_metadata() or ())
    else: raise ValueError("unknown correlation policy")
    all_responses={name:call.result(timeout=5) for name,call in calls.items()}
    evidence={"policy":policy,"assigned_to":"current","selected_completion":source_label,"selected_response":chosen,"selected_metadata":metadata,"all_responses":all_responses}
    channel.close()
    if a.evidence: print(json.dumps(evidence,sort_keys=True))
    else:
        report=chosen["report"]
        if not report or any(c in report for c in "\r\n\x00"): raise ValueError("invalid RPC report")
        print(report)
if __name__=="__main__": sys.exit(main())
