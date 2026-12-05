#!/usr/bin/env python3
"""Resume an HTTP range transfer with either naive or validator-bound policy."""
import argparse
import http.client
import json
import os
import sys


def request(host,port,headers):
    connection=http.client.HTTPConnection(host,port,timeout=5); connection.request("GET","/artifact",headers=headers); response=connection.getresponse(); body=response.read(); evidence={"status":response.status,"etag":response.getheader("ETag"),"content_range":response.getheader("Content-Range"),"body":body.decode("utf-8")}; connection.close(); return body,evidence

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--evidence",action="store_true"); a=p.parse_args(); host=os.environ["RELEASE_HTTP_HOST"]; port=int(os.environ["RELEASE_HTTP_PORT"]); policy=os.environ["RELEASE_RANGE_POLICY"]
    first,e1=request(host,port,{"Range":"bytes=0-11"}); headers={"Range":"bytes=12-"}
    if policy=="if-range": headers["If-Range"]=e1["etag"]
    second,e2=request(host,port,headers)
    if e2["status"]==206: result=first+second
    elif e2["status"]==200: result=second
    else: raise ValueError("unexpected resume status")
    text=result.decode("utf-8")
    if not text.endswith("\n") or any(c in text[:-1] for c in "\r\n\x00"): raise ValueError("assembled report must be one line")
    if a.evidence: print(json.dumps({"policy":policy,"first":e1,"second":e2,"result":text},sort_keys=True))
    else: sys.stdout.buffer.write(result)
if __name__=="__main__": sys.exit(main())
