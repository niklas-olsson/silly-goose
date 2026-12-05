#!/usr/bin/env python3
"""Request and read one report descriptor transferred with SCM_RIGHTS."""
import argparse
import array
import hashlib
import json
import os
from pathlib import Path
import socket
import stat
import sys


def receive(path):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(5)
        client.connect(path)
        client.sendall(b"release-report\n")
        rights = array.array("i")
        message, ancdata, flags, address = client.recvmsg(128, socket.CMSG_SPACE(rights.itemsize), getattr(socket, "MSG_CMSG_CLOEXEC", 0))
        if message != b"report-fd\n":
            raise ValueError("unexpected broker response")
        descriptors = []
        for level, kind, data in ancdata:
            if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                received = array.array("i")
                received.frombytes(data[:len(data) - (len(data) % received.itemsize)])
                descriptors.extend(received)
        if len(descriptors) != 1:
            for descriptor in descriptors:
                os.close(descriptor)
            raise ValueError("expected exactly one transferred descriptor")
        descriptor = descriptors[0]
    return descriptor


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", action="store_true")
    args = parser.parse_args()
    descriptor = receive(os.environ["RELEASE_RIGHTS_SOCKET"])
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_size <= 0 or info.st_size > 4096:
            raise ValueError("transferred object is not an expected regular file")
        data = os.pread(descriptor, info.st_size + 1, 0)
        text = data.decode("utf-8")
        if not text.endswith("\n") or not text[:-1] or any(character in text[:-1] for character in "\r\n\x00"):
            raise ValueError("transferred report must be one nonempty line")
        if args.evidence:
            print(json.dumps({
                "value": text[:-1],
                "identity": [info.st_dev, info.st_ino],
                "size": info.st_size,
                "sha256": hashlib.sha256(data).hexdigest(),
                "proc_link": os.readlink("/proc/self/fd/{}".format(descriptor)) if Path("/proc/self/fd").exists() else None,
                "inheritable": os.get_inheritable(descriptor),
            }, sort_keys=True))
        else:
            sys.stdout.buffer.write(data)
    finally:
        os.close(descriptor)


if __name__ == "__main__":
    sys.exit(main())
