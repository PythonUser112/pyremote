#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test der EncryptedProtocol-Klasse
"""

import random

from pyremote.connection import ProtocolData
from pyremote.encrypted import EncryptedProtocol
from pyremote.utils import StructInstance


class ProtocolValue(ProtocolData):
    """Testprotokoll"""

    value: str


class MockServerProtocol(EncryptedProtocol):
    """Testklasse für das Protokoll"""

    def __init__(self):
        super().__init__(header=b"EXAMPLE")

    def end_connection(self) -> bytes:
        """Wird hier zwar nicht gebraucht, ist aber notwendig wegen der abstrakten Klasse"""
        return b""

    def get_connection_end(self) -> StructInstance:
        return ProtocolValue(
            value="end"
        )  # Sicher nicht die best practice, aber für den Test reichts

    def get_invalid(self) -> StructInstance:
        return ProtocolValue(
            value="invalid"
        )  # Sicher nicht die best practice, aber für den Test reichts

    def generate_handshake(self) -> bytes:
        """Wird hier zwar nicht gebraucht, ist aber notwendig wegen der abstrakten Klasse"""
        return b""

    def is_handshake(self, _data: bytes) -> bool:
        """Wird hier zwar nicht gebraucht, ist aber notwendig wegen der abstrakten Klasse"""
        return False

    def is_handshake_struct(self, _struct: StructInstance) -> bool:
        """Wird hier zwar nicht gebraucht, ist aber notwendig wegen der abstrakten Klasse"""
        return False

    def process_handshake(self, _data: bytes) -> StructInstance:
        """Wird hier zwar nicht gebraucht, ist aber notwendig wegen der abstrakten Klasse"""
        return ProtocolValue(value="Handshake")

    def generate_struct(self, data: bytes) -> StructInstance:
        return ProtocolValue(value=data.decode("utf-8"))

    def parse_struct(self, data: ProtocolValue) -> bytes:
        return data.value.encode("utf-8")


print("Generating keys...")
server_protocol_1 = MockServerProtocol()
server_protocol_2 = MockServerProtocol()
print("Done!")

print("Exchanging keys...")
server_protocol_2.other_pubkey = server_protocol_1.pubkey
server_protocol_1.other_pubkey = server_protocol_2.pubkey
print("Done!")

print("Testing...")
for i in range(2001):
    str_length = random.randint(1, 100)
    string = ""
    for _ in range(str_length):
        string += chr(random.randint(32, 126))
    data = server_protocol_1.encode_data(ProtocolValue(value=string))
    value = server_protocol_2.decode_data(data).value
    if i % 100 == 0:
        print(f"Try #{i}, encrypting '{string}', sent '{data}', got '{value}'")
    if value != string:
        print("ERROR: value mismatch!")
        break
else:
    print("Fully tested, no errors occured!")
