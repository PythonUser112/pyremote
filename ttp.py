#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Klasse, um Texte verschlüsselt zu übertragen

Klassen:
    - TextTransferProtocol
    - TTPServer
    - TTPClient
"""

from collections.abc import Callable

import base64
import rsa

from .connection import Client, ProtocolData, Server
from .encrypted import EncryptedProtocol
from .utils import StructInstance


class TextTransferProtocolText(ProtocolData):
    """Wrapperklasse für Strings"""

    text: str


class TextTransferProtocolConnectionEnd(ProtocolData):
    """Markerklasse für beendete Verbindungen"""


class TextTransferProtocolInvalid(ProtocolData):
    """Markerklasse für ungültige Daten"""


class TextTransferProtocolHandshake(ProtocolData):
    """Markerklasse für Handshakes"""


class TextTransferProtocol(EncryptedProtocol):
    """Implementiert das TextTransferProtocol, ein Protokoll zum verschlüsselten Versenden von Text"""

    is_server: bool

    def __init__(self, *, is_server: bool = False):
        super().__init__(header=b"TTPv1")

    def end_connection(self) -> bytes:
        return b"TTPv1 EXIT\x00"

    def get_connection_end(self) -> StructInstance:
        return TextTransferProtocolConnectionEnd()

    def get_invalid(self) -> StructInstance:
        return TextTransferProtocolInvalid()

    def generate_handshake(self) -> bytes:
        key_bytes = base64.b64encode(
            self.pubkey.save_pkcs1("DER")
        )  # Speichert den Schlüssel
        return b"TTPv1 HANDSHAKE;" + key_bytes

    def is_handshake(self, data: bytes) -> bool:
        return data.startswith(b"TTPv1 HANDSHAKE")

    def is_handshake_struct(self, struct: StructInstance) -> bool:
        return TextTransferProtocolHandshake.is_substruct(struct)

    def process_handshake(self, data: bytes) -> StructInstance:
        if b";" in data:
            key_bytes = data.split(b";", maxsplit=1)[
                1
            ]  # Parst den öffentlichen Schlüssel
            key = rsa.PublicKey.load_pkcs1(
                base64.b64decode(key_bytes), "DER"
            )  # Lädt den öffentlichen Schlüssel
            self.other_pubkey = key
        return TextTransferProtocolHandshake()

    def generate_struct(self, data: bytes) -> StructInstance:
        return TextTransferProtocolText(text=data.decode("utf-8"))

    def parse_struct(self, data: ProtocolData) -> bytes:
        return data.text.encode("utf-8")


class TTPServer(Server):
    """Klasse, die den TTP-Server implementiert."""

    callback: Callable[
        [str], str
    ]  # Eine Funktion, die einen String als Parameter hat und einen String zurückgibt

    def __init__(
        self,
        *,
        host: str,
        port: int,
        callback: Callable[[str], str],
        timeout: int = -1,
    ):
        super().__init__(
            host=host,
            port=port,
            protocol=TextTransferProtocol(is_server=True),
            timeout=timeout,
        )
        self.callback = callback

    def handle_data(
        self,
        _address: tuple[str, int],
        received: StructInstance,
    ) -> tuple[StructInstance, bool]:
        """Bearbeitet einkommende Daten"""
        if TextTransferProtocolConnectionEnd.is_substruct(received):
            return received, True
        if TextTransferProtocolHandshake.is_substruct(received):
            return TextTransferProtocolHandshake(), False
        if TextTransferProtocolInvalid.is_substruct(received):
            return received, True
        string = received.text
        return TextTransferProtocolText(text=self.callback(string)), False


class TTPClient(Client):
    """Klasse, die den TTP-Client implementiert"""

    def __init__(self, host: str, port: int, timeout: int = -1):
        super().__init__(
            host=host,
            port=port,
            timeout=timeout,
            protocol=TextTransferProtocol(is_server=False),
        )

    def _connect_hook(self):
        """Führt einen Handshake durch. Wird implizit aufgerufen, sobald  die Verbindung funktioniert hat"""
        self.send_data(TextTransferProtocolHandshake())

    def send(self, text: str) -> str:
        """Sendet Text zum Server"""
        received = self.send_data(TextTransferProtocolText(text=text))
        if TextTransferProtocolText.is_substruct(received):
            return received.text
        if TextTransferProtocolConnectionEnd.is_substruct(received):
            self.connection.close()  # Beendet die Verbindung
            self.connection_alive = False
            return ""
        raise ValueError(f"Received invalid data: {received}")
