#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Basisklassen für verschlüsselte Verbindungen

Klassen:
    - EncryptedProtocol
"""

import abc
import base64
from typing import Optional, Self

from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad
from Crypto.Random import get_random_bytes

import rsa

from .connection import Protocol, ProtocolData
from .utils.typesafety import enforce_typing

# TODO: Hybride Verschlüsselung einsetzen


class EncryptedProtocol(Protocol):
    """Implementierung eines Protokolls, das simple Austausche beherrscht."""

    pubkey: rsa.PublicKey
    privkey: rsa.PrivateKey
    other_pubkey: rsa.PublicKey
    header: bytes
    signature_method: str

    def clone_and_bind(self, address: tuple[str, int]) -> Self:
        """Klont die Protokollklasse, damit other_pubkey getrennt ist, ohne
        dass neue Schlüssel erstellt werden"""
        return type(self)(
            header=self.header,
            signature_method=self.signature_method,
            keys=(self.pubkey, self.privkey),
        )

    @enforce_typing
    def __init__(
        self,
        *,
        header: bytes,
        signature_method: str = "SHA-512",
        keys: Optional[tuple[rsa.PublicKey, rsa.PrivateKey]] = None
    ):
        if not isinstance(header, bytes):
            raise ValueError("Can't use '{header}' as header, expected bytes")
        if keys:
            self.pubkey = keys[0]
            self.privkey = keys[1]
        else:
            self.pubkey, self.privkey = rsa.newkeys(2048)
        self.header = header
        self.signature_method = signature_method

    def encode_data(self, data: ProtocolData) -> bytes:
        """Verschlüsselt und signiert zu übertragende Daten"""
        if self.is_handshake_struct(data):
            return self.generate_handshake() + b"\x00"
        key = get_random_bytes(32)
        # 32 Bytes = 256 Bits
        to_encrypt = self.parse_struct(data)
        cipher = AES.new(key, AES.MODE_CBC)
        initvector = cipher.iv
        encrypted_data = cipher.encrypt(pad(to_encrypt, AES.block_size))
        encrypted_key = rsa.encrypt(key + initvector, self.other_pubkey)
        signature = rsa.sign(
            to_encrypt + key + initvector, self.privkey, self.signature_method
        )
        return (
            self.header
            + b";"
            + base64.b64encode(encrypted_key)
            + b";"
            + base64.b64encode(encrypted_data)
            + b";"
            + base64.b64encode(signature)
            + b"\x00"
        )

    def is_transfer_completed(self, data: bytes) -> bool:
        """Schaut, ob die Daten auf ein Nullbyte enden"""
        return data.endswith(b"\00")

    def decode_data(self, data: bytes) -> ProtocolData:
        """Entschlüsselt Nachrichten und prüft deren Signatur"""
        data = data[:-1]  # Ignoriert das Nullbyte
        if self.is_handshake(data):
            return self.process_handshake(data)
        data = data.split(b";")
        if not data[0] == self.header:
            return self.get_invalid()
        if not len(data) == 4:
            return self.get_invalid()
        try:
            encrypted_key = base64.b64decode(data[1])
            encrypted_data = base64.b64decode(data[2])
            signature = base64.b64decode(data[3])
            try:
                decrypted_key = rsa.decrypt(encrypted_key, self.privkey)
                if not len(decrypted_key) == 48:
                    return self.get_invalid()
                aeskey = decrypted_key[:32]
                initvector = decrypted_key[32:]
                cipher = AES.new(aeskey, AES.MODE_CBC, initvector)
                decrypted_data = unpad(
                    cipher.decrypt(encrypted_data), AES.block_size
                )
                self.early_data_hook(decrypted_data)
                method = rsa.verify(
                    decrypted_data + aeskey + initvector,
                    signature,
                    self.other_pubkey,
                )
                if method != self.signature_method:
                    return self.get_invalid()
            except (rsa.VerificationError, rsa.DecryptionError):
                # Ungültige Nachricht
                return self.get_invalid()
        except TypeError:
            return self.get_invalid()
        return self.generate_struct(decrypted_data)

    def early_data_hook(self, data: bytes):
        """Wird aufgerufen, sobald die Daten entschlüsselt sind."""

    # Generische Werte
    @abc.abstractmethod
    def get_connection_end(self) -> ProtocolData:
        """Liefert einen Wert für beendete Verbindungen"""

    @abc.abstractmethod
    def get_invalid(self) -> ProtocolData:
        """Liefert einen Wert für falsche Daten"""

    # Handshake
    @abc.abstractmethod
    def generate_handshake(self) -> bytes:
        """Liefert einen Schlüsselaustausch"""

    @abc.abstractmethod
    def is_handshake(self, data: bytes) -> bool:
        """Gibt zurück, ob ein Handshake vorliegt"""

    @abc.abstractmethod
    def is_handshake_struct(self, struct: ProtocolData) -> bool:
        """Gibt zurück, ob ein Struct ein Handshake bewirkt"""

    @abc.abstractmethod
    def process_handshake(self, data: bytes) -> ProtocolData:
        """Bearbeitet einen Handshake"""

    # Zu verschickende Daten
    @abc.abstractmethod
    def generate_struct(self, data: bytes) -> ProtocolData:
        """Liest Bytedaten und generiert daraus ein Struct"""

    @abc.abstractmethod
    def parse_struct(self, data: ProtocolData) -> bytes:
        """Parst ein Struct und liefert die Daten"""
