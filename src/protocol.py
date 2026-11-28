"""Wire-format helpers for LanChat messages.

The text protocol uses ``|``-separated fields.  The message type is always
the first field:

* ``HELLO|username|tcp_port``
* ``MSG|sender|message``
* ``FILE|sender|filename|file_size|tcp_port`` (tcp_port is optional)
* ``BYE|username``

Newlines are transport framing and are therefore not included in a built
message.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, Mapping, Optional, Union


MessageType = str
TextOrBytes = Union[str, bytes, bytearray, memoryview]

HELLO = "HELLO"
MSG = "MSG"
FILE = "FILE"
BYE = "BYE"

SUPPORTED_TYPES = frozenset((HELLO, MSG, FILE, BYE))


def recv_exact(sock: Any, length: int) -> bytes:
    """Read exactly ``length`` bytes from a socket.

    Raises ``EOFError`` if the connection closes before all bytes arrive.
    """
    if isinstance(length, bool) or not isinstance(length, int) or length < 0:
        raise ValueError("length must be a non-negative integer")

    chunks = bytearray()
    while len(chunks) < length:
        chunk = sock.recv(length - len(chunks))
        if not chunk:
            raise EOFError(
                f"connection closed after {len(chunks)} of {length} bytes"
            )
        chunks.extend(chunk)
    return bytes(chunks)


def _text(value: TextOrBytes) -> str:
    if isinstance(value, str):
        text = value
    elif isinstance(value, (bytes, bytearray, memoryview)):
        text = bytes(value).decode("utf-8")
    else:
        raise TypeError("message must be str or bytes")
    return text.rstrip("\r\n")


def _field(value: object, name: str) -> str:
    if value is None:
        raise ValueError(f"{name} is required")
    text = str(value).strip()
    if not text:
        raise ValueError(f"{name} must not be empty")
    if "|" in text or "\r" in text or "\n" in text:
        raise ValueError(f"{name} must not contain |, CR or LF")
    return text


def build_hello(username: str, tcp_port: Optional[int] = None) -> str:
    """Build a HELLO message."""
    fields = [HELLO, _field(username, "username")]
    if tcp_port is not None:
        if isinstance(tcp_port, bool):
            raise ValueError("tcp_port must be a valid port")
        try:
            port = int(tcp_port)
        except (TypeError, ValueError):
            raise ValueError("tcp_port must be a valid port")
        if not 1 <= port <= 65535:
            raise ValueError("tcp_port must be between 1 and 65535")
        fields.append(str(port))
    return "|".join(fields)


def build_msg(sender: str, text: str) -> str:
    """Build an MSG message."""
    sender_field = _field(sender, "sender")
    if text is None:
        raise ValueError("text is required")
    message = str(text)
    if "\r" in message or "\n" in message:
        raise ValueError("text must not contain CR or LF")
    return f"{MSG}|{sender_field}|{message}"


def build_file(
    sender: str,
    filename: str,
    file_size: int,
    tcp_port: Optional[int] = None,
) -> str:
    """Build a FILE message.

    ``tcp_port`` is optional and is only included when supplied.
    """
    sender_field = _field(sender, "sender")
    filename_field = _field(filename, "filename")
    if isinstance(file_size, bool):
        raise ValueError("file_size must be a non-negative integer")
    try:
        size = int(file_size)
    except (TypeError, ValueError):
        raise ValueError("file_size must be a non-negative integer")
    if size < 0:
        raise ValueError("file_size must be a non-negative integer")

    fields = [FILE, sender_field, filename_field, str(size)]
    if tcp_port is not None:
        if isinstance(tcp_port, bool):
            raise ValueError("tcp_port must be a valid port")
        try:
            port = int(tcp_port)
        except (TypeError, ValueError):
            raise ValueError("tcp_port must be a valid port")
        if not 1 <= port <= 65535:
            raise ValueError("tcp_port must be between 1 and 65535")
        fields.append(str(port))
    return "|".join(fields)


def build_bye(username: str) -> str:
    """Build a BYE message."""
    return f"{BYE}|{_field(username, 'username')}"


def parse_hello(message: TextOrBytes) -> Dict[str, Any]:
    parsed = parse_message(message)
    if parsed["type"] != HELLO:
        raise ValueError("not a HELLO message")
    return parsed


def parse_msg(message: TextOrBytes) -> Dict[str, Any]:
    parsed = parse_message(message)
    if parsed["type"] != MSG:
        raise ValueError("not an MSG message")
    return parsed


def parse_file(message: TextOrBytes) -> Dict[str, Any]:
    parsed = parse_message(message)
    if parsed["type"] != FILE:
        raise ValueError("not a FILE message")
    return parsed


def parse_bye(message: TextOrBytes) -> Dict[str, Any]:
    parsed = parse_message(message)
    if parsed["type"] != BYE:
        raise ValueError("not a BYE message")
    return parsed


def parse_message(message: TextOrBytes) -> Dict[str, Any]:
    """Parse a LanChat text message into a dictionary."""
    text = _text(message)
    if not text:
        raise ValueError("message must not be empty")

    parts = text.split("|")
    message_type = parts[0].strip().upper()
    if message_type not in SUPPORTED_TYPES:
        raise ValueError(f"unsupported message type: {message_type or 'empty'}")

    if message_type == HELLO:
        if len(parts) not in (2, 3):
            raise ValueError("HELLO requires username and optional tcp_port")
        result: Dict[str, Any] = {
            "type": HELLO,
            "username": _field(parts[1], "username"),
        }
        if len(parts) == 3:
            result["tcp_port"] = _parse_port(parts[2])
        return result

    if message_type == MSG:
        if len(parts) < 3:
            raise ValueError("MSG requires sender and text")
        return {
            "type": MSG,
            "sender": _field(parts[1], "sender"),
            "text": "|".join(parts[2:]),
        }

    if message_type == FILE:
        if len(parts) not in (4, 5):
            raise ValueError("FILE requires sender, filename, size and optional tcp_port")
        try:
            size = int(parts[3].strip())
        except (TypeError, ValueError):
            raise ValueError("file_size must be a non-negative integer")
        if size < 0:
            raise ValueError("file_size must be a non-negative integer")
        result = {
            "type": FILE,
            "sender": _field(parts[1], "sender"),
            "filename": _field(parts[2], "filename"),
            "size": size,
        }
        if len(parts) == 5:
            result["tcp_port"] = _parse_port(parts[4])
        return result

    if len(parts) != 2:
        raise ValueError("BYE requires username")
    return {"type": BYE, "username": _field(parts[1], "username")}


def _parse_port(value: str) -> int:
    try:
        port = int(value.strip())
    except (TypeError, ValueError):
        raise ValueError("tcp_port must be a valid port")
    if not 1 <= port <= 65535:
        raise ValueError("tcp_port must be between 1 and 65535")
    return port


# Short, conventional aliases.
build_hello_message = build_hello
build_msg_message = build_msg
build_file_message = build_file
build_bye_message = build_bye
parse_hello_message = parse_hello
parse_msg_message = parse_msg
parse_file_message = parse_file
parse_bye_message = parse_bye

# Generic names used by network modules.
def build_message(message_type: str, *args: Any, **kwargs: Any) -> str:
    builders = {
        HELLO: build_hello,
        MSG: build_msg,
        FILE: build_file,
        BYE: build_bye,
    }
    key = str(message_type).strip().upper()
    if key not in builders:
        raise ValueError(f"unsupported message type: {key or 'empty'}")
    return builders[key](*args, **kwargs)


def encode_message(message_type: str, *args: Any, **kwargs: Any) -> str:
    return build_message(message_type, *args, **kwargs)


decode_message = parse_message