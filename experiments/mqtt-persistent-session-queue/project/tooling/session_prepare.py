#!/usr/bin/env python3
import argparse
import socket
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mqtt_wire import connect,packet,read,utf8
def main():
 p=argparse.ArgumentParser();p.add_argument("--host",required=True);p.add_argument("--port",type=int,required=True);p.add_argument("--topic",required=True);p.add_argument("--client-id",required=True);a=p.parse_args()
 with socket.create_connection((a.host,a.port),timeout=5) as s:
  s.sendall(connect(a.client_id,False));assert read(s)==(0x20,b"\x00\x00");s.sendall(packet(0x82,b"\x00\x01"+utf8(a.topic)+b"\x01"));assert read(s)==(0x90,b"\x00\x01\x01");s.sendall(b"\xe0\x00")
if __name__=="__main__":sys.exit(main())
