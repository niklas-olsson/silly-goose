#!/usr/bin/env python3
import argparse,json,os,socket,sys
def v(n):
 o=bytearray()
 while True:
  x=n%128;n//=128
  if n:x|=128
  o.append(x)
  if not n:return bytes(o)
def u(s):b=s.encode();return len(b).to_bytes(2,"big")+b
def p(k,b):return bytes([k])+v(len(b))+b
def ex(s,n):
 d=b""
 while len(d)<n:
  q=s.recv(n-len(d))
  if not q:raise EOFError
  d+=q
 return d
def read(s):
 f=ex(s,1)[0];m=1;n=0
 while True:
  x=ex(s,1)[0];n+=(x&127)*m
  if not x&128:return f,ex(s,n)
  m*=128
def main():
 a=argparse.ArgumentParser();a.add_argument("--evidence",action="store_true");x=a.parse_args();h=os.environ["RELEASE_MQTT_HOST"];port=int(os.environ["RELEASE_MQTT_PORT"]);topic=os.environ["RELEASE_MQTT_TOPIC"]
 with socket.create_connection((h,port),timeout=5) as s:
  s.sendall(p(0x10,u("MQTT")+b"\x04\x02\x00\x1e"+u("fresh-subscriber")));assert ex(s,4)==b"\x20\x02\x00\x00";s.sendall(p(0x82,b"\x00\x01"+u(topic)+b"\x00"));assert read(s)==(0x90,b"\x00\x01\x00");f,b=read(s);s.sendall(b"\xe0\x00")
 n=int.from_bytes(b[:2],"big");t=b[2:2+n].decode();value=b[2+n:].decode()
 if f>>4!=3 or not f&1 or t!=topic:raise ValueError("expected retained publish")
 if x.evidence:print(json.dumps({"topic":t,"retain":True,"value":value},sort_keys=True))
 else:print(value)
if __name__=="__main__":sys.exit(main())
