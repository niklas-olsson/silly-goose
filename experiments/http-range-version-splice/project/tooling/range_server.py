#!/usr/bin/env python3
"""Serve two HTTP representations and switch versions after the first range."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import signal
import threading


class State:
    def __init__(self, a, b, log):
        self.versions = [(a, '"v1"'), (b, '"v2"')]
        self.current = 0
        self.log = Path(log)
        self.lock = threading.Lock()

    def record(self, item):
        with self.lock:
            with self.log.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(item, sort_keys=True) + "\n")


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--a",required=True); p.add_argument("--b",required=True); p.add_argument("--ready",required=True); p.add_argument("--log",required=True); a=p.parse_args()
    state=State(Path(a.a).read_bytes(),Path(a.b).read_bytes(),a.log)
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            with state.lock:
                body,etag=state.versions[state.current]
            range_header=self.headers.get("Range"); if_range=self.headers.get("If-Range")
            status=200; start=0; response=body
            if range_header:
                if not range_header.startswith("bytes=") or "," in range_header:
                    self.send_error(416); return
                start_token,end_token=range_header[6:].split("-",1)
                try:
                    start=int(start_token); end=int(end_token) if end_token else len(body)-1
                except ValueError: self.send_error(416); return
                if start<0 or start>=len(body) or end<start: self.send_error(416); return
                end=min(end,len(body)-1)
                if if_range and if_range!=etag:
                    status=200; start=0; end=len(body)-1; response=body
                else:
                    status=206; response=body[start:end+1]
            self.send_response(status); self.send_header("Content-Type","application/octet-stream"); self.send_header("ETag",etag); self.send_header("Content-Length",str(len(response)))
            if status==206: self.send_header("Content-Range","bytes {}-{}/{}".format(start,end,len(body)))
            self.end_headers(); self.wfile.write(response)
            state.record({"path":self.path,"range":range_header,"if_range":if_range,"status":status,"etag":etag,"bytes":len(response)})
            if state.current==0 and range_header=="bytes=0-11":
                with state.lock: state.current=1
        def log_message(self,*_): pass
    server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    Path(a.ready).write_text(json.dumps({"host":"127.0.0.1","port":server.server_port})+"\n")
    signal.signal(signal.SIGTERM,lambda *_: server.shutdown())
    server.serve_forever()
if __name__=="__main__": main()
