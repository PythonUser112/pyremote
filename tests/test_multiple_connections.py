#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test der TextTransferProtocol-Klassen mit mehreren gleichzeitigen Verbindungen
"""

import random
from threading import Thread
import time

from pyremote.ttp import TTPServer, TTPClient

PORT = 6000


def generate_random_string() -> str:
    str_length = random.randint(1, 100)
    string = ""
    for _ in range(str_length):
        string += chr(random.randint(32, 126))
    return string


class ClientThread(Thread):
    """Implementiert einen Client-Thread"""

    encrypted: bool = False

    def __init__(self, encrypted: bool, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.encrypted = encrypted

    def run(self):
        print("CLIENT launching and handshaking")
        with TTPClient(
            host="127.0.0.1", port=PORT, timeout=5, encrypted=self.encrypted
        ) as client:
            print("CLIENT handshake finished")
            for i in range(1000):
                string = generate_random_string()
                reversed_string = string[::-1]
                out = client.send(string)
                if i % 100 == 0:
                    print(
                        f"Try {i}, client sent {string}, expected {reversed_string}, got {out}"
                    )
                assert out == reversed_string, "Output mismatch"
            print("CLIENT shutting down")
        print("CLIENT shut down")

def callback(data: str) -> str:
    return data[::-1]


def test(encrypted: bool, max_workers: int):
    print("Testing, encryption:", encrypted)
    print("SERVER launching")
    server = TTPServer(
        host="127.0.0.1",
        port=PORT,
        callback=callback,
        timeout=1,
        encrypted=encrypted,
        max_workers=max_workers,
    )
    print("SERVER running")
    with server:
        time.sleep(2)
        thread1 = ClientThread(encrypted)
        thread2 = ClientThread(encrypted)
        thread1.start()
        thread2.start()
        thread1.join()
        thread2.join()
        print("SERVER shutting down")
    print("SERVER shut down")


if __name__ == "__main__":
    test(False, 1)
    test(True, 2)
