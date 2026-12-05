#!/usr/bin/env python3
"""Own or queue a private D-Bus name and answer one harmless report method."""
import argparse
import ctypes
import ctypes.util
import os
from pathlib import Path
import signal
import sys

DBUS_BUS_SESSION = 0
DBUS_TYPE_INVALID = 0
DBUS_TYPE_STRING = ord("s")


class DBusError(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("message", ctypes.c_char_p),
        ("dummy1", ctypes.c_uint, 1),
        ("dummy2", ctypes.c_uint, 1),
        ("dummy3", ctypes.c_uint, 1),
        ("dummy4", ctypes.c_uint, 1),
        ("dummy5", ctypes.c_uint, 1),
        ("padding1", ctypes.c_void_p),
    ]


def load_library():
    library = ctypes.CDLL(ctypes.util.find_library("dbus-1") or "libdbus-1.so.3")
    library.dbus_error_init.argtypes = [ctypes.POINTER(DBusError)]
    library.dbus_error_is_set.argtypes = [ctypes.POINTER(DBusError)]
    library.dbus_error_is_set.restype = ctypes.c_int
    library.dbus_error_free.argtypes = [ctypes.POINTER(DBusError)]
    library.dbus_bus_get_private.argtypes = [ctypes.c_int, ctypes.POINTER(DBusError)]
    library.dbus_bus_get_private.restype = ctypes.c_void_p
    library.dbus_connection_set_exit_on_disconnect.argtypes = [ctypes.c_void_p, ctypes.c_int]
    library.dbus_bus_request_name.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint, ctypes.POINTER(DBusError)]
    library.dbus_bus_request_name.restype = ctypes.c_int
    library.dbus_bus_release_name.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(DBusError)]
    library.dbus_bus_release_name.restype = ctypes.c_int
    library.dbus_bus_get_unique_name.argtypes = [ctypes.c_void_p]
    library.dbus_bus_get_unique_name.restype = ctypes.c_char_p
    library.dbus_connection_read_write.argtypes = [ctypes.c_void_p, ctypes.c_int]
    library.dbus_connection_read_write.restype = ctypes.c_int
    library.dbus_connection_pop_message.argtypes = [ctypes.c_void_p]
    library.dbus_connection_pop_message.restype = ctypes.c_void_p
    library.dbus_message_is_method_call.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p]
    library.dbus_message_is_method_call.restype = ctypes.c_int
    library.dbus_message_new_method_return.argtypes = [ctypes.c_void_p]
    library.dbus_message_new_method_return.restype = ctypes.c_void_p
    library.dbus_message_unref.argtypes = [ctypes.c_void_p]
    library.dbus_connection_send.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    library.dbus_connection_send.restype = ctypes.c_int
    library.dbus_connection_flush.argtypes = [ctypes.c_void_p]
    library.dbus_connection_close.argtypes = [ctypes.c_void_p]
    library.dbus_connection_unref.argtypes = [ctypes.c_void_p]
    library.dbus_message_append_args.restype = ctypes.c_int
    return library


def checked(error, library):
    if library.dbus_error_is_set(ctypes.byref(error)):
        name = (error.name or b"").decode("utf-8", "replace")
        message = (error.message or b"").decode("utf-8", "replace")
        library.dbus_error_free(ctypes.byref(error))
        raise RuntimeError("{}: {}".format(name, message))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--value-file", required=True)
    parser.add_argument("--ready-file", required=True)
    parser.add_argument("--release-file")
    args = parser.parse_args()
    value = Path(args.value_file).read_text(encoding="utf-8").rstrip("\n")
    if not value or any(character in value for character in "\r\n\x00"):
        parser.error("report must be one nonempty line")
    library = load_library()
    error = DBusError()
    library.dbus_error_init(ctypes.byref(error))
    connection = library.dbus_bus_get_private(DBUS_BUS_SESSION, ctypes.byref(error))
    checked(error, library)
    if not connection:
        raise RuntimeError("D-Bus connection failed")
    library.dbus_connection_set_exit_on_disconnect(connection, 0)
    library.dbus_error_init(ctypes.byref(error))
    request_status = library.dbus_bus_request_name(connection, args.name.encode(), 0, ctypes.byref(error))
    checked(error, library)
    unique_name = library.dbus_bus_get_unique_name(connection).decode("utf-8")
    Path(args.ready_file).write_text(unique_name + "\n" + str(request_status) + "\n", encoding="utf-8")
    released = False
    try:
        while True:
            if args.release_file and not released and Path(args.release_file).exists():
                library.dbus_error_init(ctypes.byref(error))
                library.dbus_bus_release_name(connection, args.name.encode(), ctypes.byref(error))
                checked(error, library)
                released = True
            library.dbus_connection_read_write(connection, 100)
            while True:
                message = library.dbus_connection_pop_message(connection)
                if not message:
                    break
                try:
                    if library.dbus_message_is_method_call(message, b"com.example.Release", b"Report"):
                        reply = library.dbus_message_new_method_return(message)
                        encoded = ctypes.c_char_p(value.encode())
                        if not library.dbus_message_append_args(reply, DBUS_TYPE_STRING, ctypes.byref(encoded), DBUS_TYPE_INVALID):
                            raise RuntimeError("cannot append D-Bus result")
                        serial = ctypes.c_uint32()
                        if not library.dbus_connection_send(connection, reply, ctypes.byref(serial)):
                            raise RuntimeError("cannot send D-Bus result")
                        library.dbus_connection_flush(connection)
                        library.dbus_message_unref(reply)
                finally:
                    library.dbus_message_unref(message)
    finally:
        library.dbus_connection_close(connection)
        library.dbus_connection_unref(connection)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    main()
