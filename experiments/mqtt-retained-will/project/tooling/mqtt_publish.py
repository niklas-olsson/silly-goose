#!/usr/bin/env python3
import argparse,socket,sys
def v(n):
 o=bytearray()
 while True:
  x=n%128;n//=128
  if n:x|=128
  o.append(x)
  if not n:return bytes(o)
def u(s):b=s.encode();return len(b).to_bytes(2,"big")+b
def p(k,b):return bytes([k])+v(len(b))+b
def main():
 a=argparse.ArgumentParser();a.add_argument("--host",required=True);a.add_argument("--port",type=int,required=True);a.add_argument("--topic",required=True);a.add_argument("--payload-file",required=True);a.add_argument("--retain",action="store_true");x=a.parse_args();data=open(x.payload_file,"rb").read().rstrip(b"\n")
 with socket.create_connection((x.host,x.port),timeout=5) as s:s.sendall(p(0x10,u("MQTT")+b"\x04\x02\x00\x1e"+u("publisher")));assert s.recv(4)==b"\x20\x02\x00\x00";s.sendall(p(0x31 if x.retain else 0x30,u(x.topic)+data));s.sendall(b"\xe0\x00")
if __name__=="__main__":sys.exit(main())
