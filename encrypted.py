#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Basisklassen für verschlüsselte Verbindungen

Klassen:
    - EncryptedProtocol

Exception:
    - DecryptionError
"""

import abc  # Tools für abstrakte Klassen
import rsa  # Hilft beim Verschlüsseln und Signieren der Daten

from .connection import Protocol, StructInstance


class EncryptedProtocol(Protocol):
    """Implementierung eines Protokolls, das simple Austausche beherrscht."""

    pubkey: rsa.PublicKey
    privkey: rsa.PrivateKey
    other_pubkey: rsa.PublicKey
    header: bytes
    SIGNATURE_METHOD: str = (
        "SHA-512"  # Standardhashmethode, benötigt für Signaturen
    )

    def __init__(self, header: bytes):
        if not isinstance(header, bytes):
            raise ValueError("Can't use '{header}' as header, expected bytes")
        self.pubkey, self.privkey = rsa.newkeys(1024)
        self.header = header

    def encode_data(self, data: StructInstance) -> bytes:
        """Verschlüsselt und signiert zu übertragende Daten"""
        if self.is_handshake_struct(data):
            return self.generate_handshake()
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
            + str(len(encrypted)).encode("utf-8")
            + b";"
            + encrypted
            + b";"
            + signature
        )

    def decode_data(self, data: bytes) -> StructInstance:
        """Entschlüsselt Nachrichten und prüft deren Signatur"""
        if not data.startswith(self.header):
            return self.get_invalid()
        if self.is_handshake(data):
            return self.process_handshake(data)
        data = data[len(self.header) + 1 :]  # Ignoriert den Header
        try:
            content_length = data.split(b";", maxsplit=1)[0]
            data = data[
                len(content_length) + 1 :
            ]  # Ignoriert die mitgesendete Länge
            content_length = int(content_length)
            decoded = rsa.decrypt(data[:content_length], self.privkey)
            signature = data[content_length + 1 :]
            try:
                method = rsa.verify(decoded, signature, self.other_pubkey)
                if method != self.SIGNATURE_METHOD:
                    return self.get_invalid()
            except rsa.VerificationError:
                # The message is invalid!
                return self.get_invalid()
        except TypeError:
            return self.get_invalid()
        return self.generate_struct(decoded)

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
