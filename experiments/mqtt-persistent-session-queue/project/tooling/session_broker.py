#!/usr/bin/env python3
import argparse
import json
import signal
import socket
import threading
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mqtt_wire import exact,packet,read,take_utf8,utf8
class Broker:
 def __init__(self,log):self.log=Path(log);self.lock=threading.Lock();self.sessions={};self.online={};self.stop=threading.Event();self.next_packet=100
 def record(self,item):
  with self.lock:
   with self.log.open("a",encoding="utf-8") as f:f.write(json.dumps(item,sort_keys=True)+"\n")
 def deliver(self,c,topic,payload):
  with self.lock:self.next_packet=(self.next_packet%65535)+1;pid=self.next_packet
  c.sendall(packet(0x32,utf8(topic)+pid.to_bytes(2,"big")+payload));self.record({"event":"deliver","topic":topic,"packet_id":pid,"payload_hex":payload.hex()})
 def client(self,c,peer):
  c.settimeout(10);client_id=None;clean=True;grace=False
  try:
   first,body=read(c)
   if first>>4!=1:raise ValueError("CONNECT required")
   protocol,pos=take_utf8(body,0);level=body[pos];flags=body[pos+1];pos+=4;client_id,pos=take_utf8(body,pos);clean=bool(flags&2)
   if clean:self.sessions.pop(client_id,None)
   present=client_id in self.sessions
   session=self.sessions.setdefault(client_id,{"subscriptions":{},"queue":[]})
   self.online[client_id]=c;c.sendall(b"\x20\x02"+bytes([1 if present and not clean else 0,0]));self.record({"event":"connect","client_id":client_id,"clean":clean,"session_present":present and not clean})
   for topic,payload in list(session["queue"]):self.deliver(c,topic,payload)
   session["queue"].clear()
   while not self.stop.is_set():
    first,body=read(c);kind=first>>4
    if kind==8:
     pid=body[:2];topic,pos=take_utf8(body,2);qos=body[pos];session["subscriptions"][topic]=qos;c.sendall(packet(0x90,pid+bytes([qos])));self.record({"event":"subscribe","client_id":client_id,"topic":topic,"qos":qos})
    elif kind==3:
     topic,pos=take_utf8(body,0);qos=(first>>1)&3;pid=None
     if qos:pid=int.from_bytes(body[pos:pos+2],"big");pos+=2
     payload=body[pos:]
     for sid,s in self.sessions.items():
      if topic in s["subscriptions"]:
       if sid in self.online:
        self.deliver(self.online[sid],topic,payload)
       elif not clean or sid!=client_id:
        s["queue"].append((topic,payload));self.record({"event":"queued","client_id":sid,"topic":topic,"payload_hex":payload.hex()})
     if qos==1:c.sendall(packet(0x40,pid.to_bytes(2,"big")))
    elif kind==4:self.record({"event":"puback","client_id":client_id,"packet_id":int.from_bytes(body,"big")})
    elif kind==14:self.record({"event":"disconnect","client_id":client_id});grace=True;return
    elif kind==12:c.sendall(b"\xd0\x00")
    else:raise ValueError("unsupported packet")
  except (EOFError,ConnectionError,OSError,ValueError,socket.timeout) as e:self.record({"event":"end","client_id":client_id,"detail":type(e).__name__})
  finally:
   if client_id:self.online.pop(client_id,None)
   if clean and client_id:self.sessions.pop(client_id,None)
   c.close()
 def serve(self,ready):
  s=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);s.bind(("127.0.0.1",0));s.listen();s.settimeout(.2);Path(ready).write_text(json.dumps({"host":"127.0.0.1","port":s.getsockname()[1]})+"\n")
  try:
   while not self.stop.is_set():
    try:c,p=s.accept()
    except socket.timeout:continue
    threading.Thread(target=self.client,args=(c,p),daemon=True).start()
  finally:s.close()
def main():
 p=argparse.ArgumentParser();p.add_argument("--ready",required=True);p.add_argument("--log",required=True);a=p.parse_args();b=Broker(a.log);signal.signal(signal.SIGTERM,lambda *_:b.stop.set());b.serve(a.ready)
if __name__=="__main__":main()
