#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Basisklassen für Verbindungsaufbau

Klassen:
    - Protocol: Basiskalsse für Server-Client-Protokolle
    - ProtocolData: Basisklasse für in Protokollen ausgetauschte Daten
    - Server: Basisklasse für Serverobjekte
    - Client: Basisklasse für Clientobjekte
"""

import abc  # Stellt Tools für abstrakte Klassen bereit
import socket  # Stellt die Verbindung her
import sys  # Wird für die Fehlerausgabe verwendet
import threading  # Wird benötigt, um die Verbindung nebenher aufrecht zu erhalten
import time
from typing import Optional, Self, Union

from .utils import enforce_typing, Struct


class ProtocolData(Struct):
    """Wrapperklasse für Protokolldaten"""


class Protocol(abc.ABC):
    """Basisklasse für Protokolle"""

    def clone_and_bind(self, address: tuple[str, int]) -> Self:
        """Wird aufgerufen, um einen Klon anzufertigen, aber zum Beispiel
        bei EncryptedProtocol kein neues Schlüsselpaar anzufertigen"""
        return type(self)()  # Erstellt ein neues Objekt

    @abc.abstractmethod
    def decode_data(self, data: bytes) -> ProtocolData:
        """Dekodiert empfangene Daten"""

    @abc.abstractmethod
    def encode_data(self, data: ProtocolData) -> bytes:
        """Kodiert zu sendende Daten"""

    @abc.abstractmethod
    def end_connection(self) -> bytes:
        """Die Abschlusstrennung"""

    @abc.abstractmethod
    def is_transfer_completed(self, data: bytes) -> bool:
        """Gibt zurück, ob die empfangenen Daten vollständig sind"""


class Server(abc.ABC):
    """Basisklasse für einen Server"""

    main_thread: threading.Thread
    worker_count: Optional[threading.Semaphore]
    binding_exception: Optional[Exception]
    binding_complete: bool
    is_open: bool
    host: str
    port: int
    timeout:  Union[int, float]
    protocol: Protocol

    #  Das "*" macht, dass man Parameter benennen muss
    @enforce_typing  # Sorgt dafür, dass die Typen stimmen müssen
    def __init__(
        self,
        /,
        *,
        host: str,
        port: int,
        protocol: Protocol,
        timeout: Union[int, float] = 1,
        max_workers: int = -1,
    ):
        self.is_open = False
        self.host = host
        self.port = port
        self.timeout = timeout
        self.protocol = protocol
        if max_workers > 0:
            self.worker_count = threading.Semaphore(value=max_workers)
        else:
            self.worker_count = None

    @abc.abstractmethod
    def handle_data(
        self, address: tuple[str, int], received: ProtocolData
    ) -> tuple[ProtocolData, bool]:
        """Verarbeitet empfangene Daten."""

    def _handle_connection(
        self, address: tuple[str, int], connection: socket.socket
    ):
        def release_semaphor():
            if self.worker_count:
                self.worker_count.release()
        connection.settimeout(self.timeout)
        proto = self.protocol.clone_and_bind(address)
        with connection:
            connection.sendall(b"OK\x00")
            while self.is_open:
                buffer = b""  # Definiert einen Zwischenspeicher
                try:
                    while not proto.is_transfer_completed(buffer):
                        data = connection.recv(
                            1024
                        )  # Empfängt 1024 Bytes an Daten
                        if not data:  # Die Verbindung wurde geschlossen
                            connection.setblocking(True)
                            connection.close()
                            release_semaphor()
                            return
                        buffer += data
                except TimeoutError:
                    connection.sendall(
                        proto.end_connection()
                    )  # Der Client hat sich wohl aufgehangen
                    connection.setblocking(True)
                    connection.close()
                    release_semaphor()
                    return
                if buffer == proto.end_connection():
                    connection.setblocking(True)
                    connection.close()
                    release_semaphor()
                    return
                protocol_data = proto.decode_data(buffer)
                to_send, quit_connection = self.handle_data(
                    address, protocol_data
                )
                if quit_connection:
                    connection.sendall(proto.end_connection())
                    release_semaphor()
                    return
                buffer = proto.encode_data(to_send)
                connection.sendall(buffer)
            connection.sendall(proto.end_connection())
            connection.setblocking(True)
            connection.close()
            release_semaphor()

    def _mainloop(self):
        main_socket = socket.socket(
            family=socket.AF_INET,  # Benutzt IPv4
            type=socket.SOCK_STREAM,  # Benutzt TCP, ein verlustfreies Übertragungsprotokoll
        )
        main_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        main_socket.settimeout(self.timeout)
        threads = []
        with main_socket:  # Stellt sicher, dass der socket geschlossen wird
            try:
                main_socket.bind(
                    (self.host, self.port)
                )  # Verbindet den Socket
                self.binding_complete = True
            except Exception as e:
                self.binding_exception = e
                self.binding_complete = True
                return
            # Akzeptiert höchstens eine wartende Verbindung, bevor der
            # Verbindungsaufbau scheitert.
            main_socket.listen(1)
            while self.is_open:
                try:
                    if self.worker_count:
                        self.worker_count.acquire()
                    con, addr = (
                        main_socket.accept()
                    )  # Nimmt eine Verbindung an
                    thread = threading.Thread(
                        target=self._handle_connection, args=(addr, con)
                    )
                    threads.append(thread)
                    thread.start()
                except TimeoutError:
                    pass
            main_socket.setblocking(
                True
            )  # Das Programm wartet, bis der Client geschlossen ist
            main_socket.close()
            for thread in threads:
                if thread.is_alive():
                    thread.join()

    def __enter__(self):
        if self.is_open:
            raise RuntimeError("Can't restart an already running server")
        self.is_open = True
        self.binding_complete = False
        self.binding_exception = None
        # Lässt die Hauptscheife nebenläufig ablaufen
        self.main_thread = threading.Thread(target=self._mainloop)
        self.main_thread.start()
        while not self.binding_complete:
            time.sleep(0.01)  # Wartet, bis der Thread hochgefahren ist
        if self.binding_exception:
            raise self.binding_exception
        return self

    def __exit__(self, _exc_type, _exc_value, _exc_tb):
        self.is_open = False
        while self.main_thread.is_alive():
            try:
                self.main_thread.join()  # Wartet, bis die Hauptschleife beendet ist
            except KeyboardInterrupt:
                print(
                    "\x1b[31mKeyboard interrupt noticed, "
                    "but still shutting down\x1b[0m",
                    flush=True,
                    file=sys.stderr,
                )


class Client:
    """Basisklasse für Clients.

    Zum Absetzen eines Requests den Client in einen with-Block packen::

    with Client(host=HOST, port=PORT, protocol=PROTOCOL, timeout=TIMEOUT) as client:
        ...

    """

    connection: socket.socket
    connection_alive: bool
    host: str
    port: int
    protocol: Protocol
    timeout: int

    @enforce_typing
    def __init__(
        self, host: str, port: int, protocol: Protocol, timeout: int = -1
    ):
        self.timeout = timeout
        self.protocol = protocol
        self.host = host
        self.port = port

    def send_raw(self, data: bytes) -> bytes:
        """Sendet Rohdaten"""
        self.connection.sendall(data)
        buffer = b""  # Definiert einen Zwischenspeicher
        while not self.protocol.is_transfer_completed(buffer):
            data = self.connection.recv(1024)  # Empfängt 1024 Bytes an Daten
            if not data:
                raise ConnectionAbortedError
            buffer += data
        return buffer

    def send_data(self, data: ProtocolData) -> ProtocolData:
        """Sendet Protokolldaten"""
        raw_out = self.protocol.encode_data(data)
        raw_in = self.send_raw(raw_out)
        if raw_in == self.protocol.end_connection():
            self.connection_alive = False
            self.connection.close()
        return self.protocol.decode_data(raw_in)

    def __enter__(self):
        self.connection = socket.socket(
            family=socket.AF_INET,  # Benutzt IPv4
            type=socket.SOCK_STREAM,  # Benutzt TCP, ein verlustfreies Übertragungsprotokoll
        )
        self.connection.settimeout(self.timeout)
        self.connection.connect((self.host, self.port))
        self.connection_alive = True
        buffer = b""
        while not buffer.endswith(
            b"\x00"
        ):  # Wartet, bis eine Verbindung möglich ist
            data = self.connection.recv(1024)
            if not data:
                self.connection.close()
                raise ConnectionError("Couldn't connect: No response")
            buffer += data
        self._connect_hook()
        return self

    def _connect_hook(self):
        """Wird aufgerufen, sobald die Verbindung gestartet wird"""

    def __exit__(self, _exc_type, _exc_value, _exc_tb):
        if self.connection_alive:
            self.connection.sendall(self.protocol.end_connection())
            self.connection.close()
            self.connection_alive = False
