#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Definition des SimpleShareProtocol, weiterführende Klassen mit Unterstützung
für Objektaustausch, Verschlüsselung und Signaturen.

Klassen:
    - SSPServer: Klasse für Serverobjekte
    - SSPClient: Klasse für Clientobjekte
"""

import pickle  # Serialisiert Daten
from typing import Any, List  # Hilft beim deklarieren der Typen

import rsa  # Hilft beim Verschlüsseln und Signieren der Daten

from .connection import (
    Client as _Client,
    ProtocolData,
    Server as _Server,
)
from .encrypted import EncryptedProtocol
from .utils import StructInstance

# SimpleshareProtocol: Ein von mir erfundenes Protokoll, das den verschlüsselten
# und signierten Austausch von Python-Objekten vereinfacht.


class SimpleShareProtocolData(ProtocolData):
    """Wrapperklasse für das SimpleShareProtocol"""


class SimpleShareProtocolCall(SimpleShareProtocolData):
    """Substruct des SSP; Stellt einen Methodenaufruf dar"""

    command_name: str = "Call"
    target: str
    args: List[Any]


class SimpleShareProtocolConnectionEnd(SimpleShareProtocolData):
    """Substruct des SSP; Stellt ein Verbindungsende dar"""


class SimpleShareProtocolHandshake(SimpleShareProtocolData):
    """Substruct des SSP; Stellt einen Handshake (Schlüsselaustausch) dar"""

    command_name: str = "Handshake"


class SimpleShareProtocolInvalid(SimpleShareProtocolData):
    """Struct für fehlerhafte Daten"""

    command_name: str = "Invalid"


class SimpleShareProtocolGet(SimpleShareProtocolData):
    """Substruct des SSP; Stellt ein Variablenabruf dar"""

    command_name: str = "Get"
    target: str


class SimpleShareProtocolSet(SimpleShareProtocolData):
    """Substruct des SSP; Stellt einen Variablenschreibvorgang dar"""

    command_name: str = "Set"
    target: str
    value: Any


class SimpleShareProtocolValue(SimpleShareProtocolData):
    """Substruct des SSP; Stellt einen Rückgabewert einer Operation dar."""

    command_name: str = "Value"
    value: Any


class SimpleShareProtocolBase(EncryptedProtocol):
    """Implementierung eines Protokolls, das simple Austausche beherrscht."""

    def __init__(self):
        super().__init__(b"SSP1")

    def get_invalid(self) -> StructInstance:
        return SimpleShareProtocolInvalid()

    def get_connection_end(self) -> StructInstance:
        return SimpleShareProtocolConnectionEnd()

    def end_connection(self) -> bytes:
        return b"SSP1 exit;"

    def is_handshake(self, data: bytes) -> bool:
        return data.startswith(b"SSP1 HANDSHAKE")

    def is_handshake_struct(self, struct: StructInstance) -> bool:
        return SimpleShareProtocolHandshake.is_substruct(struct)


class SimpleShareProtocolServer(SimpleShareProtocolBase):
    """Die Server-seitige implementierung des SSP"""

    def generate_handshake(self) -> bytes:
        key_bytes = self.pubkey.save_pkcs1("PEM")  # Speichert den Schlüssel
        return b"SSP1 HANDSHAKE;" + key_bytes

    def parse_struct(self, data: StructInstance) -> bytes:
        if data.command_name != "Value":
            raise TypeError(
                "Can't send anything else but SimpleSharePrototolValue back"
            )
        return pickle.dumps(data.value)

    def generate_struct(self, data: bytes) -> StructInstance:
        if data == b"SSP1 HANDSHAKE":
            return SimpleShareProtocolHandshake()
        parts = data.split(";")
        method = parts[1]
        target = parts[2]
        if method == b"GET":
            return SimpleShareProtocolGet(target=target)
        if method == b"SET":
            value = pickle.loads(parts[3])
            return SimpleShareProtocolSet(target=target, value=value)
        
        return SimpleShareProtocolInvalid()


class SimpleShareProtocolClient(SimpleShareProtocolBase):
    """Die Client-seitige implementierung des SSP"""

    def generate_handshake(self) -> bytes:
        return b"SSP1 HANDSHAKE"

    def parse_struct(self, data: StructInstance) -> bytes:
        if data.command_name not in ["Set", "Get", "Call"]:
            raise TypeError("Invalid data to send")
        key_bytes = self.pubkey.save_pkcs1("PEM")  # Speichert den Schlüssel
        to_encrypt = (
            f"{key_bytes};{data.command_name.upper()};{data.target}".encode(
                "utf-8"
            )
        )
        if data.command_name == "Set":
            to_encrypt += b";" + pickle.dumps(data.value)
        elif data.command_name == "Call":
            for arg in data.args:
                to_encrypt += b";"
                to_encrypt += pickle.dumps(arg)
        return to_encrypt

    def parse_handshake(self, data: bytes) -> StructInstance:
        key_bytes = data[15:]
        self.other_pubkey = rsa.PublicKey.load_pkcs1(key_bytes, "PEM")
        return SimpleShareProtocolHandshake()

    def generate_struct(self, data: bytes) -> StructInstance:
        # Es sollte SimpleShareProtocolValue sein
        value = pickle.loads(data)
        return SimpleShareProtocolValue(value=value)


class SSPServer[T](_Server):
    """Klasse, die den SSP-Server implementiert."""

    associated_object: T

    def __init__(
        self,
        *,
        host: str,
        port: int,
        associated_object: T,
        timeout: int = -1,
    ):
        super().__init__(
            host=host,
            port=port,
            protocol=SimpleShareProtocolServer(),
            timeout=timeout,
        )
        self.associated_object = associated_object

    def handle_data(
        self,
        _address: tuple[str, int],
        received: StructInstance,
    ) -> tuple[StructInstance, bool]:
        """Bearbeitet einkommende Daten"""
        if SimpleShareProtocolConnectionEnd.is_substruct(received):
            return received, True
        if SimpleShareProtocolHandshake.is_substruct(received):
            return SimpleShareProtocolHandshake(), False
        if SimpleShareProtocolInvalid.is_substruct(received):
            return received, True
        return b"", False
