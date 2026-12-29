#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test der ObjectTransferProtocol-Klassen
"""

import random

from pyremote.otp import OTPServer, OTPClient

PORT = 6000


def generate_random_str(maxdepht=5) -> str:
    str_length = random.randint(1, 10)
    string = ""
    for _ in range(str_length):
        string += chr(random.randint(32, 126))
    return string


def generate_random_bytes(maxdepht=5) -> bytes:
    return generate_random_str(maxdepht).encode("utf-8")


def generate_random_int(maxdepht=5) -> int:
    return random.randint(1, 65535)


def generate_random_list(maxdepht=5) -> list:
    length = random.randint(1, 10)
    out = []
    for i in range(length):
        out.append(generate_random_object(maxdepht - 1))
    return out


def generate_random_tuple(maxdepht=5) -> tuple:
    return tuple(generate_random_list(maxdepht))


def generate_random_set(maxdepht=5) -> set:
    return set(generate_random_list(maxdepht))



OBJECT_POOL = (
    generate_random_bytes,
    generate_random_int,
    generate_random_list,
    generate_random_str,
    generate_random_tuple,
)


def generate_random_object(maxdepht=5) -> object:
    if not maxdepht:
        return None
    return random.choice(OBJECT_POOL)(maxdepht)


def callback(data: str) -> str:
    return data[::-1]


def test():
    print("SERVER launching")
    server = OTPServer(
        host="127.0.0.1",
        port=PORT,
        callback=callback,
        timeout=5,
    )
    print("SERVER running")
    with server:
        print("CLIENT launching and handshaking")
        with OTPClient(host="127.0.0.1", port=PORT, timeout=5) as client:
            print("CLIENT handshake finished")
            for i in range(100):
                _list = generate_random_list()
                reversed_list = list(reversed(_list))
                out = client.send(_list)
                print(
                    f"Try {i}, client sent {_list}, "
                    f"expected {reversed_list}, got {out}"
                )
                assert out == reversed_list, "Output mismatch"
            print("CLIENT shutting down")
        print("CLIENT shut down")
        print("SERVER shutting down")
    print("SERVER shut down")


if __name__ == "__main__":
    test()
