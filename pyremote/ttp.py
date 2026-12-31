#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Klasse, um Texte verschlüsselt zu übertragen
TTP ist langsamer als ein spezialisiertes Protokoll

Klassen:
    - TextTransferProtocol
    - TTPServer
    - TTPClient
"""

import base64
from collections.abc import Callable
from typing import Optional, Union

import rsa

from .connection import Client, Protocol, ProtocolData, Server
from .encrypted import EncryptedProtocol
from .utils.typesafety import enforce_typing


class TextTransferProtocolText(ProtocolData):
    """Wrapperklasse für Strings"""

    text: str


class TextTransferProtocolConnectionEnd(ProtocolData):
    """Markerklasse für beendete Verbindungen"""


class TextTransferProtocolInvalid(ProtocolData):
    """Markerklasse für ungültige Daten"""


class TextTransferProtocolHandshake(ProtocolData):
    """Markerklasse für Handshakes"""


class TextTransferProtocol(Protocol):
    """Implementiert das TextTransferProtocol, ein Protokoll zum Versenden von
    Klartext"""

    def decode_data(self, data: bytes) -> ProtocolData:
        if data == self.end_connection():
            return TextTransferProtocolConnectionEnd()
        if not data.startswith(b"TTPv1;"):
            return TextTransferProtocolInvalid()
        return TextTransferProtocolText(
            text=base64.b64decode(data[6:-1]).decode("utf-8")
        )

    def encode_data(self, data: ProtocolData) -> bytes:
        return (
            b"TTPv1;" + base64.b64encode(data.text.encode("utf-8")) + b"\x00"
        )

    def end_connection(self) -> bytes:
        return b"TTPv1 END\x00"

    def is_transfer_completed(self, data: bytes) -> bool:
        return data.endswith(b"\x00")


class SecureTextTransferProtocol(EncryptedProtocol):
    """Implementiert das SecureTextTransferProtocol, ein Protokoll zum
    verschlüsselten Versenden von Text"""

    def __init__(
        self,
        header: bytes = b"TTPSv1",
        signature_method: str = "SHA-512",
        keys: Optional[tuple[rsa.PublicKey, rsa.PrivateKey]] = None,
    ):
        super().__init__(
            header=header, signature_method=signature_method, keys=keys
        )

    def end_connection(self) -> bytes:
        return b"TTPSv1 EXIT\x00"

    def get_connection_end(self) -> ProtocolData:
        return TextTransferProtocolConnectionEnd()

    def get_invalid(self) -> ProtocolData:
        return TextTransferProtocolInvalid()

    def generate_handshake(self) -> bytes:
        key_bytes = base64.b64encode(
            self.pubkey.save_pkcs1("DER")
        )  # Speichert den Schlüssel
        return b"TTPSv1 HANDSHAKE;" + key_bytes

    def is_handshake(self, data: bytes) -> bool:
        return data.startswith(b"TTPSv1 HANDSHAKE")

    def is_handshake_struct(self, struct: ProtocolData) -> bool:
        return TextTransferProtocolHandshake.is_instance(struct)

    def process_handshake(self, data: bytes) -> ProtocolData:
        if b";" in data:
            key_bytes = data.split(b";", maxsplit=1)[
                1
            ]  # Parst den öffentlichen Schlüssel
            key = rsa.PublicKey.load_pkcs1(
                base64.b64decode(key_bytes), "DER"
            )  # Lädt den öffentlichen Schlüssel
            self.other_pubkey = key
        return TextTransferProtocolHandshake()

    def generate_struct(self, data: bytes) -> ProtocolData:
        return TextTransferProtocolText(text=data.decode("utf-8"))

    def parse_struct(self, data: ProtocolData) -> bytes:
        return data.text.encode("utf-8")


class TTPServer(Server):
    """Klasse, die den TTP-Server implementiert."""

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
        encrypted: bool,
        timeout: Union[int, float] = 5,
        max_workers: int = -1,
    ):
        protocol = TextTransferProtocol()
        if encrypted:
            protocol = SecureTextTransferProtocol()
        super().__init__(
            host=host,
            port=port,
            protocol=protocol,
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
        if TextTransferProtocolConnectionEnd.is_instance(received):
            return received, True
        if TextTransferProtocolHandshake.is_instance(received):
            return TextTransferProtocolHandshake(), False
        if TextTransferProtocolInvalid.is_instance(received):
            return received, True
        string = received.text
        return TextTransferProtocolText(text=self.callback(string)), False


class TTPClient(Client):
    """Klasse, die den TTP-Client implementiert"""

    encrypted: bool

    @enforce_typing
    def __init__(
        self, *, host: str, port: int, encrypted: bool, timeout: int = 5
    ):
        protocol = TextTransferProtocol()
        if encrypted:
            protocol = SecureTextTransferProtocol()
        super().__init__(
            host=host,
            port=port,
            timeout=timeout,
            protocol=protocol,
        )
        self.encrypted = encrypted

    def _connect_hook(self):
        """Führt einen Handshake durch. Wird implizit aufgerufen, sobald
        die Verbindung funktioniert hat"""
        if self.encrypted:
            self.send_data(TextTransferProtocolHandshake())

    @enforce_typing
    def send(self, text: str) -> str:
        """Sendet Text zum Server"""
        received = self.send_data(TextTransferProtocolText(text=text))
        if TextTransferProtocolText.is_instance(received):
            return received.text
        if TextTransferProtocolConnectionEnd.is_instance(received):
            self.connection.close()  # Beendet die Verbindung
            self.connection_alive = False
            return ""
        if TextTransferProtocolInvalid.is_instance(received):
            raise ValueError("Server didn't accept data!")
        raise ValueError(f"Received invalid data: {received}")
