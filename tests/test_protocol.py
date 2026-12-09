"""Kiểm tra đóng gói và đọc gói tin ở tầng protocol."""

import pytest

from src.protocol import (
    build_bye,
    build_file,
    build_hello,
    build_msg,
    parse_bye,
    parse_file,
    parse_hello,
    parse_message,
    parse_msg,
    recv_exact,
    recv_line,
)


class FakeSocket:
    def __init__(self, chunks):
        self.chunks = iter(chunks)

    def recv(self, size):
        return next(self.chunks, b"")


def test_recv_exact_fragments_and_early_eof():
    sock = FakeSocket([b"ab", b"c", b"de"])
    assert recv_exact(sock, 5) == b"abcde"

    with pytest.raises(EOFError):
        recv_exact(FakeSocket([b"ab", b""]), 5)


def test_recv_line_leaves_binary_bytes_for_recv_exact():
    raw = b"FILE|Bob|a.bin|3\n\x00\x01\x02"
    sock = FakeSocket([bytes([b]) for b in raw])

    assert recv_line(sock) == "FILE|Bob|a.bin|3"
    assert recv_exact(sock, 3) == b"\x00\x01\x02"


def test_build_and_parse_all_messages():
    hello = build_hello("Alice", 5001, "away")
    assert parse_hello(hello) == {"type": "HELLO", "username": "Alice", "tcp_port": 5001, "status": "away"}

    msg = build_msg("Bob", "Xin chào|A|B")
    assert parse_msg(msg) == {"type": "MSG", "sender": "Bob", "text": "Xin chào|A|B"}

    file_hdr = build_file("Bob", "notes.txt", 128)
    assert parse_file(file_hdr) == {"type": "FILE", "sender": "Bob", "filename": "notes.txt", "size": 128}

    bye = build_bye("Alice")
    assert parse_bye(bye) == {"type": "BYE", "username": "Alice"}


@pytest.mark.parametrize("bad", ["", "UNKNOWN|x", "HELLO|Alice|5000", "HELLO|Alice|5000|busy", "BYE|"])
def test_reject_malformed_messages(bad):
    with pytest.raises(ValueError):
        parse_message(bad)
