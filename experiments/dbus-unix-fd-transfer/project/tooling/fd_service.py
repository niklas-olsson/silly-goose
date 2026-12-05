#!/usr/bin/env python3
"""Return one open report descriptor from a D-Bus method."""
import argparse,ctypes,ctypes.util,json,os
from pathlib import Path
import signal,stat,sys
DBUS_BUS_SESSION=0;DBUS_TYPE_INVALID=0;DBUS_TYPE_UNIX_FD=ord("h")
class Error(ctypes.Structure):
 _fields_=[("name",ctypes.c_char_p),("message",ctypes.c_char_p),("d1",ctypes.c_uint,1),("d2",ctypes.c_uint,1),("d3",ctypes.c_uint,1),("d4",ctypes.c_uint,1),("d5",ctypes.c_uint,1),("pad",ctypes.c_void_p)]
def library():
 L=ctypes.CDLL(ctypes.util.find_library("dbus-1") or "libdbus-1.so.3");L.dbus_error_init.argtypes=[ctypes.POINTER(Error)];L.dbus_error_is_set.argtypes=[ctypes.POINTER(Error)];L.dbus_error_is_set.restype=ctypes.c_int;L.dbus_error_free.argtypes=[ctypes.POINTER(Error)];L.dbus_bus_get_private.argtypes=[ctypes.c_int,ctypes.POINTER(Error)];L.dbus_bus_get_private.restype=ctypes.c_void_p;L.dbus_connection_set_exit_on_disconnect.argtypes=[ctypes.c_void_p,ctypes.c_int];L.dbus_bus_request_name.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_uint,ctypes.POINTER(Error)];L.dbus_bus_request_name.restype=ctypes.c_int;L.dbus_bus_get_unique_name.argtypes=[ctypes.c_void_p];L.dbus_bus_get_unique_name.restype=ctypes.c_char_p;L.dbus_connection_read_write.argtypes=[ctypes.c_void_p,ctypes.c_int];L.dbus_connection_pop_message.argtypes=[ctypes.c_void_p];L.dbus_connection_pop_message.restype=ctypes.c_void_p;L.dbus_message_is_method_call.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_char_p];L.dbus_message_is_method_call.restype=ctypes.c_int;L.dbus_message_new_method_return.argtypes=[ctypes.c_void_p];L.dbus_message_new_method_return.restype=ctypes.c_void_p;L.dbus_message_append_args.restype=ctypes.c_int;L.dbus_connection_send.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.POINTER(ctypes.c_uint32)];L.dbus_connection_send.restype=ctypes.c_int;L.dbus_connection_flush.argtypes=[ctypes.c_void_p];L.dbus_message_unref.argtypes=[ctypes.c_void_p];L.dbus_connection_close.argtypes=[ctypes.c_void_p];L.dbus_connection_unref.argtypes=[ctypes.c_void_p];return L
def checked(L,e):
 if L.dbus_error_is_set(ctypes.byref(e)):
  m=(e.message or b"").decode();L.dbus_error_free(ctypes.byref(e));raise RuntimeError(m)
def main():
 p=argparse.ArgumentParser();p.add_argument("--file",required=True);p.add_argument("--ready",required=True);a=p.parse_args();fd=os.open(a.file,os.O_RDONLY);info=os.fstat(fd)
 if not stat.S_ISREG(info.st_mode):raise ValueError("report is not a regular file")
 L=library();e=Error();L.dbus_error_init(ctypes.byref(e));c=L.dbus_bus_get_private(DBUS_BUS_SESSION,ctypes.byref(e));checked(L,e);L.dbus_connection_set_exit_on_disconnect(c,0);name=b"com.example.ReportFD";L.dbus_error_init(ctypes.byref(e));status=L.dbus_bus_request_name(c,name,0,ctypes.byref(e));checked(L,e);unique=L.dbus_bus_get_unique_name(c).decode();Path(a.ready).write_text(json.dumps({"pid":os.getpid(),"unique_name":unique,"request_status":status,"identity":[info.st_dev,info.st_ino],"size":info.st_size})+"\n")
 signal.signal(signal.SIGTERM,lambda *_:sys.exit(0))
 try:
  while True:
   L.dbus_connection_read_write(c,100);m=L.dbus_connection_pop_message(c)
   if not m:continue
   try:
    if L.dbus_message_is_method_call(m,b"com.example.ReportFD",b"OpenReport"):
     r=L.dbus_message_new_method_return(m);argument=ctypes.c_int(fd)
     if not L.dbus_message_append_args(r,DBUS_TYPE_UNIX_FD,ctypes.byref(argument),DBUS_TYPE_INVALID):raise RuntimeError("cannot append Unix FD")
     serial=ctypes.c_uint32()
     if not L.dbus_connection_send(c,r,ctypes.byref(serial)):raise RuntimeError("cannot send reply")
     L.dbus_connection_flush(c);L.dbus_message_unref(r)
   finally:L.dbus_message_unref(m)
 finally:L.dbus_connection_close(c);L.dbus_connection_unref(c);os.close(fd)
if __name__=="__main__":main()
