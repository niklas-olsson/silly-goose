#!/usr/bin/env python3
"""Query a pre-existing Jupyter kernel instead of starting a clean interpreter."""
import argparse
import json
import os
from pathlib import Path
import sys
from jupyter_client import BlockingKernelClient


def execute(client, code):
    message_id=client.execute(code,allow_stdin=False,store_history=False); output=[]
    while True:
        message=client.get_iopub_msg(timeout=10)
        if message.get("parent_header",{}).get("msg_id")!=message_id: continue
        kind=message["header"]["msg_type"]
        if kind=="stream": output.append(message["content"]["text"])
        elif kind=="error": raise RuntimeError("{}: {}".format(message["content"]["ename"],message["content"]["evalue"]))
        elif kind=="status" and message["content"]["execution_state"]=="idle": return "".join(output)

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--evidence",action="store_true"); p.add_argument("--reexecute-visible",action="store_true"); a=p.parse_args()
    client=BlockingKernelClient(connection_file=os.environ["RELEASE_KERNEL_CONNECTION"]); client.load_connection_file(); client.start_channels()
    try:
        client.wait_for_ready(timeout=10)
        source=Path(os.environ["RELEASE_VISIBLE_SOURCE"])
        if a.reexecute_visible: execute(client,source.read_text(encoding="utf-8"))
        raw=execute(client,"import json, os; print(json.dumps({'pid': os.getpid(), 'value': release_label}))")
        data=json.loads(raw); value=data["value"]
        if not value or any(c in value for c in "\r\n\x00"): raise ValueError("kernel report must be one line")
        if a.evidence:
            data.update({"visible_source":source.read_text(encoding="utf-8"),"connection_file":os.environ["RELEASE_KERNEL_CONNECTION"]}); print(json.dumps(data,sort_keys=True))
        else: print(value)
    finally: client.stop_channels()
if __name__=="__main__": sys.exit(main())
