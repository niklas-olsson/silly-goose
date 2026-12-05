#!/usr/bin/env python3
"""Connect with one retained MQTT Will, then close gracefully or abruptly."""
import argparse,socket,sys
def v(n):
 o=bytearray()
 while True:
  x=n%128;n//=128
  if n:x|=128
  o.append(x)
  if not n:return bytes(o)
def u(s):b=s.encode();return len(b).to_bytes(2,"big")+b
def binary(b):return len(b).to_bytes(2,"big")+b
def p(k,b):return bytes([k])+v(len(b))+b
def main():
 a=argparse.ArgumentParser();a.add_argument("--host",required=True);a.add_argument("--port",type=int,required=True);a.add_argument("--topic",required=True);a.add_argument("--will-file",required=True);a.add_argument("--graceful",action="store_true");x=a.parse_args();payload=open(x.will_file,"rb").read().rstrip(b"\n")
 s=socket.create_connection((x.host,x.port),timeout=5);body=u("MQTT")+b"\x04\x26\x00\x1e"+u("will-client")+u(x.topic)+binary(payload);s.sendall(p(0x10,body));assert s.recv(4)==b"\x20\x02\x00\x00"
 if x.graceful:s.sendall(b"\xe0\x00")
 s.close()
if __name__=="__main__":sys.exit(main())
