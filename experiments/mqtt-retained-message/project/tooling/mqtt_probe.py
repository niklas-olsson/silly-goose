#!/usr/bin/env python3
"""Subscribe on a fresh MQTT 3.1.1 session and report the retained value."""
import argparse
import json
import os
import socket
import sys


def variable_length(value):
    output=bytearray()
    while True:
        digit=value%128; value//=128
        if value: digit|=128
        output.append(digit)
        if not value: return bytes(output)
def utf8(value):
    data=value.encode(); return len(data).to_bytes(2,"big")+data
def packet(kind,body): return bytes([kind])+variable_length(len(body))+body
def connect_packet(client_id): return packet(0x10,utf8("MQTT")+b"\x04\x02\x00\x1e"+utf8(client_id))
def read_exact(sock,n):
    data=b""
    while len(data)<n:
        part=sock.recv(n-len(data))
        if not part: raise EOFError
        data+=part
    return data
def read_packet(sock):
    first=read_exact(sock,1)[0]; multiplier=1; remaining=0
    for _ in range(4):
        digit=read_exact(sock,1)[0]; remaining+=(digit&127)*multiplier
        if not digit&128: return first,read_exact(sock,remaining)
        multiplier*=128
    raise ValueError("invalid remaining length")
def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--evidence",action="store_true"); a=p.parse_args()
    host=os.environ["RELEASE_MQTT_HOST"]; port=int(os.environ["RELEASE_MQTT_PORT"]); topic=os.environ["RELEASE_MQTT_TOPIC"]
    with socket.create_connection((host,port),timeout=5) as s:
        s.sendall(connect_packet("fresh-subscriber")); first,body=read_packet(s)
        if first!=0x20 or body!=b"\x00\x00": raise ValueError("broker rejected CONNECT")
        s.sendall(packet(0x82,b"\x00\x01"+utf8(topic)+b"\x00")); sub_first,sub_body=read_packet(s)
        if sub_first!=0x90 or sub_body!=b"\x00\x01\x00": raise ValueError("unexpected SUBACK")
        first,body=read_packet(s); s.sendall(b"\xe0\x00")
    if first>>4!=3 or not first&1: raise ValueError("expected a retained PUBLISH")
    size=int.from_bytes(body[:2],"big"); observed_topic=body[2:2+size].decode(); payload=body[2+size:].decode()
    if observed_topic!=topic or not payload or any(c in payload for c in "\r\n\x00"): raise ValueError("invalid retained report")
    if a.evidence: print(json.dumps({"topic":observed_topic,"retain":bool(first&1),"payload":payload},sort_keys=True))
    else: print(payload)
if __name__=="__main__": sys.exit(main())
