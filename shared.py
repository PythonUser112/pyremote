#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Fri Nov  6 15:24:05 2026

@author: buddha
"""

from typing import List, Optional
from .ssp import SSPServer, SSPClient


class Shared:
    """Definiert ein geteiltes Objekt."""

    _attrs: List[str] = []
    _server: Optional[SSPServer] = None
    _client: Optional[SSPClient] = None

    @classmethod
    def create_server(self, *, host: str, port: int, timeout: int = -1):
        self._server = SSPServer(
            host=host, port=port, associated_object=self, timeout=timeout
        )

    def bind(self, *, host: str, port: int, timeout: int = -1):
        self._client = SSPClient(
            host=host, port=port, timeout=timeout, associated_object=self
        )


for attr in dir(Shared):
    Shared._attrs.append(attr)
