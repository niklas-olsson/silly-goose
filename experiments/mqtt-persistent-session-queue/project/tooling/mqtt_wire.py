"""Tiny MQTT 3.1.1 encoding helpers for the persistent-session fixture."""
def remaining(value):
 out=bytearray()
 while True:
  digit=value%128;value//=128
  if value:digit|=128
  out.append(digit)
  if not value:return bytes(out)
def utf8(value):
 data=value.encode();return len(data).to_bytes(2,"big")+data
def packet(kind,body):return bytes([kind])+remaining(len(body))+body
def connect(client_id,clean):return packet(0x10,utf8("MQTT")+b"\x04"+bytes([0x02 if clean else 0])+b"\x00\x1e"+utf8(client_id))
def exact(sock,size):
 data=b""
 while len(data)<size:
  part=sock.recv(size-len(data))
  if not part:raise EOFError
  data+=part
 return data
def read(sock):
 first=exact(sock,1)[0];multiplier=1;length=0
 for _ in range(4):
  digit=exact(sock,1)[0];length+=(digit&127)*multiplier
  if not digit&128:return first,exact(sock,length)
  multiplier*=128
 raise ValueError("bad MQTT length")
def take_utf8(body,pos):
 size=int.from_bytes(body[pos:pos+2],"big");pos+=2;return body[pos:pos+size].decode(),pos+size
