#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Klasse, um Objekte verschlüsselt zu übertragen
OTP ist sehr viel langsamer als TTP und sollte höchstens in kleinen Tests
eingesetzt werden.

Klassen:
    - ObjectTransferProtocol
    - OPTerver
    - OTPClient
"""

import base64
from collections.abc import Callable
from typing import Optional, Union

import rsa

from .connection import Client, ProtocolData, Server
from .encrypted import EncryptedProtocol
from .utils.serialize import serialize, deserialize
from .utils.typesafety import enforce_typing

class ObjectTransferProtocolObject(ProtocolData):
    """Wrapperklasse für Strings"""

    data: object


class ObjectTransferProtocolConnectionEnd(ProtocolData):
    """Markerklasse für beendete Verbindungen"""


class ObjectTransferProtocolInvalid(ProtocolData):
    """Markerklasse für ungültige Daten"""


class ObjectTransferProtocolHandshake(ProtocolData):
    """Markerklasse für Handshakes"""


class ObjectTransferProtocol(EncryptedProtocol):
    """Implementiert das ObjectTransferProtocol, ein Protokoll zum
    verschlüsselten Versenden von Objekten"""

    def __init__(
        self,
        header: bytes = b"OTPv1",
        signature_method: str = "SHA-512",
        keys: Optional[tuple[rsa.PublicKey, rsa.PrivateKey]] = None,
    ):
        super().__init__(
            header=header, signature_method=signature_method, keys=keys
        )

    def end_connection(self) -> bytes:
        return b"OPTv1 EXIT\x00"

    def get_connection_end(self) -> ProtocolData:
        return ObjectTransferProtocolConnectionEnd()

    def get_invalid(self) -> ProtocolData:
        return ObjectTransferProtocolInvalid()

    def generate_handshake(self) -> bytes:
        key_bytes = base64.b64encode(
            self.pubkey.save_pkcs1("DER")
        )  # Speichert den Schlüssel
        return b"OPTv1 HANDSHAKE;" + key_bytes

    def is_handshake(self, data: bytes) -> bool:
        return data.startswith(b"OPTv1 HANDSHAKE")

    def is_handshake_struct(self, struct: ProtocolData) -> bool:
        return ObjectTransferProtocolHandshake.is_instance(struct)

    def process_handshake(self, data: bytes) -> ProtocolData:
        if b";" in data:
            key_bytes = data.split(b";", maxsplit=1)[
                1
            ]  # Parst den öffentlichen Schlüssel
            key = rsa.PublicKey.load_pkcs1(
                base64.b64decode(key_bytes), "DER"
            )  # Lädt den öffentlichen Schlüssel
            self.other_pubkey = key
        return ObjectTransferProtocolHandshake()

    def generate_struct(self, data: bytes) -> ProtocolData:
        return ObjectTransferProtocolObject(data=deserialize(data))

    def parse_struct(self, data: ObjectTransferProtocolObject) -> bytes:
        return serialize(data.data)


class OTPServer(Server):
    """Klasse, die den OTP-Server implementiert."""

    callback: Callable[
        [str], str
    ]  # Eine Funktion, die einen String als Parameter hat und einen String zurückgibt

    @enforce_typing
    def __init__(
        self,
        *,
        host: str,
        port: int,
        callback: Callable[[str], str],
        timeout: Union[int, float] = 5,
        max_workers: int = -1,
    ):
        super().__init__(
            host=host,
            port=port,
            protocol=ObjectTransferProtocol(),
            timeout=timeout,
            max_workers=max_workers,
        )
        self.callback = callback

    def handle_data(
        self,
        _address: tuple[str, int],
        received: ProtocolData,
    ) -> tuple[ProtocolData, bool]:
        """Bearbeitet einkommende Daten"""
        if ObjectTransferProtocolConnectionEnd.is_instance(received):
            return received, True
        if ObjectTransferProtocolHandshake.is_instance(received):
            return ObjectTransferProtocolHandshake(), False
        if ObjectTransferProtocolInvalid.is_instance(received):
            return received, True
        string = received.Object
        return ObjectTransferProtocolObject(Object=self.callback(string)), False


class OTPClient(Client):
    """Klasse, die den OTP-Client implementiert"""

    @enforce_typing
    def __init__(
        self, *, host: str, port: int, timeout: int = 5
    ):
        super().__init__(
            host=host,
            port=port,
            timeout=timeout,
            protocol=ObjectTransferProtocol(),
        )

    def _connect_hook(self):
        """Führt einen Handshake durch. Wird implizit aufgerufen, sobald
        die Verbindung funktioniert hat"""
        self.send_data(ObjectTransferProtocolHandshake())

    @enforce_typing
    def send(self, data: object) -> object:
        """Sendet ein Objekt zum Server"""
        received = self.send_data(ObjectTransferProtocolObject(data=data))
        if ObjectTransferProtocolObject.is_instance(received):
            return received.Object
        if ObjectTransferProtocolConnectionEnd.is_instance(received):
            self.connection.close()  # Beendet die Verbindung
            self.connection_alive = False
            return ""
        raise ValueError(f"Received invalid data: {received}")
