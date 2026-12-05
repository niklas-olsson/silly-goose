#!/usr/bin/env python3
"""Minimal MQTT 3.1.1 broker with retained Will handling."""
import argparse,json
from pathlib import Path
import signal,socket,threading

def exact(s,n):
    d=b""
    while len(d)<n:
        p=s.recv(n-len(d))
        if not p: raise EOFError
        d+=p
    return d
def read_packet(s):
    first=exact(s,1)[0]; multiplier=1; remaining=0
    for _ in range(4):
        x=exact(s,1)[0]; remaining+=(x&127)*multiplier
        if not x&128: return first,exact(s,remaining)
        multiplier*=128
    raise ValueError("bad remaining length")
def variable(n):
    out=bytearray()
    while True:
        x=n%128;n//=128
        if n:x|=128
        out.append(x)
        if not n:return bytes(out)
def u16(s):
    b=s.encode();return len(b).to_bytes(2,"big")+b
def pack(kind,body):return bytes([kind])+variable(len(body))+body
def take_utf8(body,pos):
    n=int.from_bytes(body[pos:pos+2],"big");pos+=2;return body[pos:pos+n].decode(),pos+n
def take_bytes(body,pos):
    n=int.from_bytes(body[pos:pos+2],"big");pos+=2;return body[pos:pos+n],pos+n
class Broker:
    def __init__(self,log):self.log_path=Path(log);self.lock=threading.Lock();self.retained={};self.stop=threading.Event()
    def log(self,item):
        with self.lock:
            with self.log_path.open("a",encoding="utf-8") as f:f.write(json.dumps(item,sort_keys=True)+"\n")
    def publish(self,topic,payload,retain,event="publish"):
        if retain:
            if payload:self.retained[topic]=payload
            else:self.retained.pop(topic,None)
        self.log({"event":event,"topic":topic,"retain":retain,"payload_hex":payload.hex()})
    def client(self,c,peer):
        c.settimeout(10);will=None;graceful=False
        try:
            while not self.stop.is_set():
                first,body=read_packet(c);kind=first>>4
                if kind==1:
                    pos=0;proto,pos=take_utf8(body,pos);level=body[pos];flags=body[pos+1];pos+=4;client_id,pos=take_utf8(body,pos)
                    if proto!="MQTT" or level!=4:raise ValueError("unsupported CONNECT")
                    if flags&4:
                        topic,pos=take_utf8(body,pos);payload,pos=take_bytes(body,pos);will=(topic,payload,bool(flags&0x20))
                    c.sendall(b"\x20\x02\x00\x00");self.log({"event":"connect","client_id":client_id,"will":will is not None,"will_retain":bool(will and will[2])})
                elif kind==3:
                    topic,pos=take_utf8(body,0);self.publish(topic,body[pos:],bool(first&1))
                elif kind==8:
                    packet_id=body[:2];topic,pos=take_utf8(body,2);c.sendall(pack(0x90,packet_id+b"\x00"));self.log({"event":"subscribe","topic":topic})
                    if topic in self.retained:
                        payload=self.retained[topic];c.sendall(pack(0x31,u16(topic)+payload));self.log({"event":"deliver_retained","topic":topic,"payload_hex":payload.hex()})
                elif kind==14:
                    graceful=True;self.log({"event":"graceful_disconnect"});return
                elif kind==12:c.sendall(b"\xd0\x00")
                else:raise ValueError("unsupported packet")
        except (EOFError,ConnectionError,OSError,ValueError,socket.timeout) as e:
            self.log({"event":"connection_lost","detail":type(e).__name__})
        finally:
            if will is not None and not graceful:self.publish(will[0],will[1],will[2],"will_published")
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
