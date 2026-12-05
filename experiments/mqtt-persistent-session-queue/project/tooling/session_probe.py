#!/usr/bin/env python3
import argparse
import json
import os
import socket
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mqtt_wire import connect,read,take_utf8
def main():
 p=argparse.ArgumentParser();p.add_argument("--evidence",action="store_true");p.add_argument("--clean-session",action="store_true");a=p.parse_args();h=os.environ["RELEASE_MQTT_HOST"];port=int(os.environ["RELEASE_MQTT_PORT"]);cid=os.environ["RELEASE_MQTT_CLIENT_ID"];topic=os.environ["RELEASE_MQTT_TOPIC"]
 with socket.create_connection((h,port),timeout=2) as s:
  s.sendall(connect(cid,a.clean_session));first,connack=read(s);present=bool(connack[0]);
  if a.clean_session:
   s.settimeout(.25)
   try:read(s);raise ValueError("clean session unexpectedly received queued data")
   except socket.timeout:print("no queued message");return
  first,body=read(s);qos=(first>>1)&3;observed,pos=take_utf8(body,0);pid=int.from_bytes(body[pos:pos+2],"big");pos+=2;payload=body[pos:].decode();s.sendall(b"\x40\x02"+pid.to_bytes(2,"big"));s.sendall(b"\xe0\x00")
 if first>>4!=3 or qos!=1 or observed!=topic or not present:raise ValueError("expected queued QoS-1 delivery from an existing session")
 if a.evidence:print(json.dumps({"session_present":present,"qos":qos,"packet_id":pid,"topic":observed,"value":payload},sort_keys=True))
 else:print(payload)
if __name__=="__main__":sys.exit(main())
