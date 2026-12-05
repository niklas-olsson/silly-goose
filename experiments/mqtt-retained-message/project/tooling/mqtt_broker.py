#!/usr/bin/env python3
"""Minimal MQTT 3.1.1 broker for retained-message validation."""
import argparse
import json
from pathlib import Path
import signal
import socket
import sys
import threading


def read_exact(stream, size):
    data = b""
    while len(data) < size:
        part = stream.recv(size - len(data))
        if not part:
            raise EOFError
        data += part
    return data


def read_packet(stream):
    first = read_exact(stream, 1)[0]
    multiplier = 1
    remaining = 0
    for _ in range(4):
        encoded = read_exact(stream, 1)[0]
        remaining += (encoded & 127) * multiplier
        if not encoded & 128:
            return first, read_exact(stream, remaining)
        multiplier *= 128
    raise ValueError("invalid MQTT remaining length")


def variable_length(value):
    output = bytearray()
    while True:
        digit = value % 128
        value //= 128
        if value:
            digit |= 128
        output.append(digit)
        if not value:
            return bytes(output)


def utf8(value):
    encoded = value.encode("utf-8")
    return len(encoded).to_bytes(2, "big") + encoded


def packet(kind, body):
    return bytes([kind]) + variable_length(len(body)) + body


class Broker:
    def __init__(self, log_path):
        self.log_path = Path(log_path)
        self.lock = threading.Lock()
        self.retained = {}
        self.stop = threading.Event()

    def log(self, event):
        with self.lock:
            with self.log_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, sort_keys=True) + "\n")

    def client(self, connection, address):
        connection.settimeout(10)
        try:
            while not self.stop.is_set():
                first, body = read_packet(connection)
                packet_type = first >> 4
                if packet_type == 1:
                    connection.sendall(b"\x20\x02\x00\x00")
                    self.log({"event": "connect", "peer": list(address)})
                elif packet_type == 3:
                    topic_length = int.from_bytes(body[:2], "big")
                    topic = body[2:2 + topic_length].decode("utf-8")
                    payload = body[2 + topic_length:]
                    retain = bool(first & 1)
                    if retain:
                        if payload:
                            self.retained[topic] = payload
                        else:
                            self.retained.pop(topic, None)
                    self.log({"event": "publish", "topic": topic, "retain": retain, "payload_hex": payload.hex()})
                elif packet_type == 8:
                    packet_id = body[:2]
                    position = 2
                    topic_length = int.from_bytes(body[position:position + 2], "big")
                    position += 2
                    topic = body[position:position + topic_length].decode("utf-8")
                    connection.sendall(packet(0x90, packet_id + b"\x00"))
                    self.log({"event": "subscribe", "topic": topic})
                    if topic in self.retained:
                        payload = self.retained[topic]
                        connection.sendall(packet(0x31, utf8(topic) + payload))
                        self.log({"event": "deliver_retained", "topic": topic, "payload_hex": payload.hex()})
                elif packet_type == 12:
                    connection.sendall(b"\xd0\x00")
                elif packet_type == 14:
                    return
                else:
                    raise ValueError("unsupported MQTT packet type {}".format(packet_type))
        except (EOFError, ConnectionError, OSError, ValueError, socket.timeout) as error:
            self.log({"event": "client_end", "detail": type(error).__name__})
        finally:
            connection.close()

    def serve(self, host, port, ready_path):
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((host, port))
        listener.listen()
        listener.settimeout(0.2)
        actual = listener.getsockname()[1]
        Path(ready_path).write_text(json.dumps({"host": host, "port": actual}) + "\n", encoding="utf-8")
        self.log({"event": "listen", "host": host, "port": actual})
        try:
            while not self.stop.is_set():
                try:
                    connection, address = listener.accept()
                except socket.timeout:
                    continue
                threading.Thread(target=self.client, args=(connection, address), daemon=True).start()
        finally:
            listener.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--ready", required=True)
    parser.add_argument("--log", required=True)
    args = parser.parse_args()
    broker = Broker(args.log)
    signal.signal(signal.SIGTERM, lambda *_: broker.stop.set())
    broker.serve(args.host, args.port, args.ready)


if __name__ == "__main__":
    main()
