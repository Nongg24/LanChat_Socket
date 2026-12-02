"""Wire-format helpers for LanChat messages.

Each message uses ``|``-separated fields with a trailing ``\\n`` on TCP streams:
* ``HELLO|username|tcp_port|status``
* ``MSG|sender|text``
* ``FILE|sender|filename|file_size``
* ``BYE|username``
"""

from __future__ import annotations

from typing import Any, Dict, Union

TextOrBytes = Union[str, bytes, bytearray, memoryview]

HELLO = "HELLO"
MSG = "MSG"
FILE = "FILE"
BYE = "BYE"
VALID_STATUSES = frozenset(("online", "away"))


def recv_exact(sock: Any, length: int) -> bytes:
    """Read exactly ``length`` bytes from a socket or raise ``EOFError``."""
    if isinstance(length, bool) or not isinstance(length, int) or length < 0:
        raise ValueError("length must be a non-negative integer")
    chunks = bytearray()
    while len(chunks) < length:
        chunk = sock.recv(length - len(chunks))
        if not chunk:
            raise EOFError(f"connection closed after {len(chunks)} of {length} bytes")
        chunks.extend(chunk)
    return bytes(chunks)


def recv_line(sock: Any, max_bytes: int = 4096) -> bytes:
    """Read a ``\\n``-terminated line 1 byte at a time so binary payloads stay unread."""
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0:
        raise ValueError("max_bytes must be a positive integer")
    buf = bytearray()
    while True:
        chunk = sock.recv(1)
        if not chunk:
            raise EOFError("connection closed" if not buf else "connection closed before newline")
        if chunk == b"\n":
            return bytes(buf).rstrip(b"\r\n")
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise ValueError(f"header line exceeds {max_bytes} bytes")


def _field(value: object, name: str) -> str:
    if value is None:
        raise ValueError(f"{name} is required")
    text = str(value).strip()
    if not text:
        raise ValueError(f"{name} must not be empty")
    if "|" in text or "\r" in text or "\n" in text:
        raise ValueError(f"{name} must not contain |, CR or LF")
    return text


def _parse_int(value: object, name: str, min_val: int, max_val: int | None = None) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer")
    try:
        num = int(str(value).strip() if isinstance(value, str) else value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be an integer")
    if num < min_val or (max_val is not None and num > max_val):
        raise ValueError(f"{name} out of range")
    return num


def _parse_status(value: object) -> str:
    status = _field(value, "status").lower()
    if status not in VALID_STATUSES:
        raise ValueError("status must be 'online' or 'away'")
    return status


def build_hello(username: str, tcp_port: int, status: str = "online") -> str:
    return f"{HELLO}|{_field(username, 'username')}|{_parse_int(tcp_port, 'tcp_port', 1, 65535)}|{_parse_status(status)}"


def build_msg(sender: str, text: str) -> str:
    if text is None:
        raise ValueError("text is required")
    message = str(text)
    if "\r" in message or "\n" in message:
        raise ValueError("text must not contain CR or LF")
    return f"{MSG}|{_field(sender, 'sender')}|{message}"


def build_file(sender: str, filename: str, file_size: int) -> str:
    return f"{FILE}|{_field(sender, 'sender')}|{_field(filename, 'filename')}|{_parse_int(file_size, 'file_size', 0)}"


def build_bye(username: str) -> str:
    return f"{BYE}|{_field(username, 'username')}"


def parse_message(message: TextOrBytes) -> Dict[str, Any]:
    """Parse a LanChat wire message into a dictionary."""
    if isinstance(message, (bytes, bytearray, memoryview)):
        text = bytes(message).decode("utf-8")
    elif isinstance(message, str):
        text = message
    else:
        raise TypeError("message must be str or bytes")

    text = text.rstrip("\r\n")
    if not text:
        raise ValueError("message must not be empty")

    parts = text.split("|")
    msg_type = parts[0].strip().upper()

    if msg_type == HELLO:
        if len(parts) != 4:
            raise ValueError("HELLO requires username, tcp_port and status")
        return {
            "type": HELLO,
            "username": _field(parts[1], "username"),
            "tcp_port": _parse_int(parts[2], "tcp_port", 1, 65535),
            "status": _parse_status(parts[3]),
        }
    if msg_type == MSG:
        if len(parts) < 3:
            raise ValueError("MSG requires sender and text")
        return {"type": MSG, "sender": _field(parts[1], "sender"), "text": "|".join(parts[2:])}
    if msg_type == FILE:
        if len(parts) != 4:
            raise ValueError("FILE requires sender, filename and size")
        return {
            "type": FILE,
            "sender": _field(parts[1], "sender"),
            "filename": _field(parts[2], "filename"),
            "size": _parse_int(parts[3], "file_size", 0),
        }
    if msg_type == BYE:
        if len(parts) != 2:
            raise ValueError("BYE requires username")
        return {"type": BYE, "username": _field(parts[1], "username")}
    raise ValueError(f"unsupported message type: {msg_type or 'empty'}")


def _parse_typed(message: TextOrBytes, expected: str) -> Dict[str, Any]:
    parsed = parse_message(message)
    if parsed["type"] != expected:
        raise ValueError(f"not a {expected} message")
    return parsed


def parse_hello(message: TextOrBytes) -> Dict[str, Any]:
    return _parse_typed(message, HELLO)


def parse_msg(message: TextOrBytes) -> Dict[str, Any]:
    return _parse_typed(message, MSG)


def parse_file(message: TextOrBytes) -> Dict[str, Any]:
    return _parse_typed(message, FILE)


def parse_bye(message: TextOrBytes) -> Dict[str, Any]:
    return _parse_typed(message, BYE)
