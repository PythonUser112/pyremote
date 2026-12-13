#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test der Shared-Klasse

@author: buddha
"""

from pyremote.shared import Shared

class Test(Shared):
    """Testklasse"""

test_server = Test.create_server(host="127.0.0.1", port=6000)
test_client = Test()
test_client.bind("127.0.0.1", 6000)
