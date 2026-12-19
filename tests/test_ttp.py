#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test der TextTransferProtocol-Klassen
"""

import random

from pyremote.ttp import TTPServer, TTPClient

PORT = 6004


def generate_random_string() -> str:
    str_length = random.randint(1, 100)
    string = ""
    for _ in range(str_length):
        string += chr(random.randint(32, 126))
    return string


def callback(data: str) -> str:
    print(data)
    return data[::-1]


def test(encrypted: bool):
    print("Testing, encryption:", encrypted)
    print("SERVER launching")
    server = TTPServer(
        host="127.0.0.1",
        port=PORT,
        callback=callback,
        timeout=5,
        encrypted=encrypted,
    )
    print("SERVER running")
    with server:
        print("CLIENT launching and handshaking")
        with TTPClient(
            host="127.0.0.1", port=PORT, timeout=5, encrypted=encrypted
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
                if out != reversed_string:
                    print("Mismatch!")
                    break
            print("CLIENT shutting down")
        print("CLIENT shut down")
        print("SERVER shutting down")
    print("SERVER shut down")


test(False)
