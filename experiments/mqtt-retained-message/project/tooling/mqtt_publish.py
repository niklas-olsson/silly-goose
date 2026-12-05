#!/usr/bin/env python3
"""Publish one MQTT 3.1.1 QoS-0 message."""
import argparse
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
def connect_packet(client_id):
    body=utf8("MQTT")+b"\x04\x02\x00\x1e"+utf8(client_id)
    return packet(0x10,body)
def read_exact(sock,n):
    data=b""
    while len(data)<n:
        part=sock.recv(n-len(data))
        if not part: raise EOFError
        data+=part
    return data
def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--host",required=True); p.add_argument("--port",required=True,type=int); p.add_argument("--topic",required=True); p.add_argument("--payload-file",required=True); p.add_argument("--retain",action="store_true"); a=p.parse_args()
    payload=open(a.payload_file,"rb").read().rstrip(b"\n")
    with socket.create_connection((a.host,a.port),timeout=5) as s:
        s.sendall(connect_packet("publisher")); assert read_exact(s,4)==b"\x20\x02\x00\x00"
        s.sendall(packet(0x31 if a.retain else 0x30,utf8(a.topic)+payload)); s.sendall(b"\xe0\x00")
    return 0
if __name__=="__main__": sys.exit(main())
