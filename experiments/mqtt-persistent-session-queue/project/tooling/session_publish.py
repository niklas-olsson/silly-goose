#!/usr/bin/env python3
import argparse
import socket
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mqtt_wire import connect,packet,read,utf8
def main():
 p=argparse.ArgumentParser();p.add_argument("--host",required=True);p.add_argument("--port",type=int,required=True);p.add_argument("--topic",required=True);p.add_argument("--payload-file",required=True);a=p.parse_args();payload=open(a.payload_file,"rb").read().rstrip(b"\n")
 with socket.create_connection((a.host,a.port),timeout=5) as s:
  s.sendall(connect("publisher",True));assert read(s)==(0x20,b"\x00\x00");s.sendall(packet(0x32,utf8(a.topic)+b"\x00\x07"+payload));assert read(s)==(0x40,b"\x00\x07");s.sendall(b"\xe0\x00")
if __name__=="__main__":sys.exit(main())
