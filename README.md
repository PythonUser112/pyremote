# Pyremote
pyremote is a small python framework for networking and remote connections

## Requirements

| Package | Version |
|---------|---------|
| rsa     |   4.9.1 |

## Contents

|     Module       |         Function and Contents         |         Important Classes and Functions        |
|------------------|---------------------------------------|------------------------------------------------|
| utils/typesafety | Helpers for enforcing typing          | check_type, enforce_typing, is_type_compatible |
| utils/serialize  | Helpers for serializing objects       | deserialize, serialize                         |
| utils/structs    | Helpers for structuring data          | Struct                                         |
| connection       | Basic connection features             | Client, Protocol, ProtocolData, Server         |
| encrypted        | Helper for encrypted Protocols        | EncryptedProtocol                              |
| ttp              | Protocol for transfering text         | TTPServer, TTPClient                           |

## Usage

### Server usage

Always encapsulate the Server in a `with`-Block to ensure correct server shutdown.

#### Own protocol

    from pyremote.connection import Protocol, ProtocolData, Server

    class ServerProtocol(Protocol):
        ...

    class MyServer(Server):
        ...
        def __init__(self, host: str, port: int, timeout:  Union[int, float] = ...):
            super().__init__(host=host, port=port, timeout=timeout, protocol=ServerProtocol())
            ...

        def handle_data(self, address: tuple[str, int], received: ProtocolData) -> tuple[ProtocolData, bool]:
            ...  # Do something with your data


    HOST = "YOURHOST"
    PORT = 6000
    TIMEOUT = 5
    ...
    with MyServer(host=HOST, port=PORT, timeout=TIMEOUT) as server:
        ...  # The server now is in its main loop, you can do other stuff here

#### TTP

    from pyremote.ttp import TTPServer
    ...
    def server_callback(data: str) -> str:
        ...

    HOST = "YOURHOST"
    PORT = 6000
    TIMEOUT = 5
    ENCRYPTED = False
    ...
    with TTPServer(host=HOST, port=PORT, timeout=TIMEOUT, encrypted=ENCRYPTED, callback=server_callback) as server:
        ...  # The server now is in its main loop, you can do other stuff here

### Client usage

Like with the server, encapsulate the Client in a `with`-Block to ensure correct shutdown

|                    Sending method                    |                 Effect                  |
|------------------------------------------------------|-----------------------------------------|
| client.send_raw(data: bytes) -> bytes                | Sends raw bytes, bypasses the protocol  |
| client.send_data(data: ProtocolData) -> ProtocolData | Sends struct data according to protocol |


#### Own protocol

    from pyremote.connection import Client, Protocol, ProtocolData

    class ClientProtocol(Protocol):
        ...

    HOST = "SERVERHOST"
    PORT = 6000
    TIMEOUT = 5
    ...
    with Client(host=HOST, port=PORT, timeout=TIMEOUT, protocol=ClientProtocol()) as client:
        ...
        received = client.send_data(data)  # Data has to be an instance of ProtocolData

#### TTP

    from pyremote.ttp import TTPServer
    ...
    def server_callback(data: str) -> str:
        ...

    HOST = "SERVERHOST"
    PORT = 6000
    TIMEOUT = 5
    ENCRYPTED = False
    ...
    with TTPClient(host=HOST, port=PORT, timeout=TIMEOUT, encrypted=ENCRYPTED) as client:
        ...
        received = client.send(data)  # data is a string

## Limitations

- pyremote needs Python version 3.12 or higher
- Due to the missing use of hybrid encryption or TLS, you can only send 245 bytes of message
- There currently is no certificate that proofs that the server isn't some attacker who wants to use man-in-the-middle
