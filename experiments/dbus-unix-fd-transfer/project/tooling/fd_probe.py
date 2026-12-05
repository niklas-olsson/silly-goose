#!/usr/bin/env python3
"""Call a D-Bus method that returns a Unix file descriptor."""
import argparse,ctypes,ctypes.util,hashlib,json,os
from pathlib import Path
import stat,sys
DBUS_BUS_SESSION=0;DBUS_TYPE_INVALID=0;DBUS_TYPE_UNIX_FD=ord("h")
class Error(ctypes.Structure):
 _fields_=[("name",ctypes.c_char_p),("message",ctypes.c_char_p),("d1",ctypes.c_uint,1),("d2",ctypes.c_uint,1),("d3",ctypes.c_uint,1),("d4",ctypes.c_uint,1),("d5",ctypes.c_uint,1),("pad",ctypes.c_void_p)]
def lib():
 L=ctypes.CDLL(ctypes.util.find_library("dbus-1") or "libdbus-1.so.3");L.dbus_error_init.argtypes=[ctypes.POINTER(Error)];L.dbus_error_is_set.argtypes=[ctypes.POINTER(Error)];L.dbus_error_is_set.restype=ctypes.c_int;L.dbus_error_free.argtypes=[ctypes.POINTER(Error)];L.dbus_bus_get_private.argtypes=[ctypes.c_int,ctypes.POINTER(Error)];L.dbus_bus_get_private.restype=ctypes.c_void_p;L.dbus_connection_set_exit_on_disconnect.argtypes=[ctypes.c_void_p,ctypes.c_int];L.dbus_message_new_method_call.argtypes=[ctypes.c_char_p,ctypes.c_char_p,ctypes.c_char_p,ctypes.c_char_p];L.dbus_message_new_method_call.restype=ctypes.c_void_p;L.dbus_connection_send_with_reply_and_block.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_int,ctypes.POINTER(Error)];L.dbus_connection_send_with_reply_and_block.restype=ctypes.c_void_p;L.dbus_message_get_args.restype=ctypes.c_int;L.dbus_message_unref.argtypes=[ctypes.c_void_p];L.dbus_connection_close.argtypes=[ctypes.c_void_p];L.dbus_connection_unref.argtypes=[ctypes.c_void_p];return L
def checked(L,e):
 if L.dbus_error_is_set(ctypes.byref(e)):
  m=(e.message or b"").decode();L.dbus_error_free(ctypes.byref(e));raise RuntimeError(m)
def main():
 p=argparse.ArgumentParser();p.add_argument("--evidence",action="store_true");a=p.parse_args();os.environ["DBUS_SESSION_BUS_ADDRESS"]=os.environ["RELEASE_DBUS_ADDRESS"];L=lib();e=Error();L.dbus_error_init(ctypes.byref(e));c=L.dbus_bus_get_private(DBUS_BUS_SESSION,ctypes.byref(e));checked(L,e);L.dbus_connection_set_exit_on_disconnect(c,0);m=L.dbus_message_new_method_call(b"com.example.ReportFD",b"/com/example/ReportFD",b"com.example.ReportFD",b"OpenReport");r=L.dbus_connection_send_with_reply_and_block(c,m,5000,ctypes.byref(e));L.dbus_message_unref(m);checked(L,e)
 if not r:raise RuntimeError("no D-Bus reply")
 fd=ctypes.c_int(-1)
 try:
  if not L.dbus_message_get_args(r,ctypes.byref(e),DBUS_TYPE_UNIX_FD,ctypes.byref(fd),DBUS_TYPE_INVALID):checked(L,e);raise RuntimeError("reply did not contain a Unix FD")
  info=os.fstat(fd.value)
  if not stat.S_ISREG(info.st_mode) or info.st_size<=0 or info.st_size>4096:raise ValueError("unexpected transferred object")
  data=os.pread(fd.value,info.st_size+1,0);text=data.decode()
  if not text.endswith("\n") or any(c in text[:-1] for c in "\r\n\x00"):raise ValueError("invalid report")
  if a.evidence:print(json.dumps({"value":text[:-1],"identity":[info.st_dev,info.st_ino],"size":info.st_size,"sha256":hashlib.sha256(data).hexdigest(),"proc_link":os.readlink("/proc/self/fd/{}".format(fd.value)) if Path("/proc/self/fd").exists() else None},sort_keys=True))
  else:sys.stdout.buffer.write(data)
 finally:
  if fd.value>=0:os.close(fd.value)
  L.dbus_message_unref(r);L.dbus_connection_close(c);L.dbus_connection_unref(c)
if __name__=="__main__":sys.exit(main())
