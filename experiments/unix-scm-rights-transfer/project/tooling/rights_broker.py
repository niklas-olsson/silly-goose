#!/usr/bin/env python3
"""Transfer an opened regular file over a Unix socket using SCM_RIGHTS."""
import argparse
import array
import json
import os
from pathlib import Path
import signal
import socket
import stat
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", required=True)
    parser.add_argument("--file", required=True)
    parser.add_argument("--ready", required=True)
    args = parser.parse_args()
    source = Path(args.file)
    descriptor = os.open(source, os.O_RDONLY)
    info = os.fstat(descriptor)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("broker source must be a regular file")
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(args.socket)
    listener.listen(4)
    listener.settimeout(0.2)
    Path(args.ready).write_text(json.dumps({
        "pid": os.getpid(),
        "source_identity": [info.st_dev, info.st_ino],
        "source_size": info.st_size,
    }) + "\n", encoding="utf-8")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        while True:
            try:
                connection, _ = listener.accept()
            except socket.timeout:
                continue
            with connection:
                request = connection.recv(64)
                if request != b"release-report\n":
                    connection.sendall(b"bad request\n")
                    continue
                rights = array.array("i", [descriptor])
                connection.sendmsg([b"report-fd\n"], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, rights)])
    finally:
        listener.close()
        os.close(descriptor)


if __name__ == "__main__":
    main()
