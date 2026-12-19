#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Basisklassen für verschlüsselte Verbindungen

Klassen:
    - EncryptedProtocol
"""

import abc  # Tools für abstrakte Klassen
import base64  # Hilft, Binärdaten als Text zu versenden
import rsa  # Hilft beim Verschlüsseln und Signieren der Daten

from .connection import Protocol
from .utils import enforce_typing, StructInstance


class EncryptedProtocol(Protocol):
    """Implementierung eines Protokolls, das simple Austausche beherrscht."""

    pubkey: rsa.PublicKey
    privkey: rsa.PrivateKey
    other_pubkey: rsa.PublicKey
    header: bytes
    signature_method: str = (
        "SHA-512"  # Standardhashmethode, benötigt für Signaturen
    )

    @enforce_typing
    def __init__(self, *, header: bytes, signature_method: str = "SHA-512"):
        if not isinstance(header, bytes):
            raise ValueError("Can't use '{header}' as header, expected bytes")
        self.pubkey, self.privkey = rsa.newkeys(2048)
        self.header = header
        self.signature_method = signature_method

    def encode_data(self, data: StructInstance) -> bytes:
        """Verschlüsselt und signiert zu übertragende Daten"""
        if self.is_handshake_struct(data):
            return self.generate_handshake() + b"\x00"
        to_encrypt = self.parse_struct(data)
        encrypted = rsa.encrypt(
            to_encrypt, self.other_pubkey
        )  # Verschlüsselt die Daten
        signature = rsa.sign(
            to_encrypt, self.privkey, "SHA-512"
        )  # Signiert die Daten
        return (
            self.header
            + b";"
            + base64.b64encode(encrypted)
            + b";"
            + base64.b64encode(signature)
            + b"\x00"
        )

    def is_transfer_completed(self, data: bytes) -> bool:
        """Schaut, ob die Daten auf ein Nullbyte enden"""
        return data.endswith(b"\00")

    def decode_data(self, data: bytes) -> StructInstance:
        """Entschlüsselt Nachrichten und prüft deren Signatur"""
        data = data[:-1]  # Ignoriert das Nullbyte
        if self.is_handshake(data):
            return self.process_handshake(data)
        data = data.split(b";")
        if not data[0] == self.header:
            return self.get_invalid()
        try:
            encrypted = base64.b64decode(data[1])
            signature = base64.b64decode(data[2])
            try:
                decrypted = rsa.decrypt(encrypted, self.privkey)
                self.early_data_hook(decrypted)
                method = rsa.verify(decrypted, signature, self.other_pubkey)
                if method != self.signature_method:
                    return self.get_invalid()
            except (rsa.VerificationError, rsa.DecryptionError):
                # The message is invalid!
                return self.get_invalid()
        except TypeError:
            return self.get_invalid()
        return self.generate_struct(decrypted)

    def early_data_hook(self, data: bytes):
        """Wird aufgerufen, sobald die Daten entschlüsselt sind."""

    # Generische Werte
    @abc.abstractmethod
    def get_connection_end(self) -> StructInstance:
        """Liefert einen Wert für beendete Verbindungen"""

    @abc.abstractmethod
    def get_invalid(self) -> StructInstance:
        """Liefert einen Wert für falsche Daten"""

    # Handshake
    @abc.abstractmethod
    def generate_handshake(self) -> bytes:
        """Liefert einen Schlüsselaustausch"""

    @abc.abstractmethod
    def is_handshake(self, data: bytes) -> bool:
        """Gibt zurück, ob ein Handshake vorliegt"""

    @abc.abstractmethod
    def is_handshake_struct(self, struct: StructInstance) -> bool:
        """Gibt zurück, ob ein Struct ein Handshake bewirkt"""

    @abc.abstractmethod
    def process_handshake(self, data: bytes) -> StructInstance:
        """Bearbeitet einen Handshake"""

    # Zu verschickende Daten
    @abc.abstractmethod
    def generate_struct(self, data: bytes) -> StructInstance:
        """Liest Bytedaten und generiert daraus ein Struct"""

    @abc.abstractmethod
    def parse_struct(self, data: StructInstance) -> bytes:
        """Parst ein Struct und liefert die Daten"""
