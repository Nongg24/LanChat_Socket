import pytest

from src.protocol import (
    build_bye,
    build_file,
    build_hello,
    build_msg,
    parse_bye,
    parse_file,
    parse_hello,
    parse_msg,
    recv_exact,
)


class ChunkedSocket:
    def __init__(self, chunks):
        self.chunks = iter(chunks)
        self.requests = []

    def recv(self, size):
        self.requests.append(size)
        return next(self.chunks, b"")


def test_recv_exact_collects_fragmented_data():
    sock = ChunkedSocket([b"ab", b"c", b"de"])

    assert recv_exact(sock, 5) == b"abcde"
    assert sock.requests == [5, 3, 2]


def test_recv_exact_returns_empty_bytes_for_zero_length():
    sock = ChunkedSocket([])

    assert recv_exact(sock, 0) == b""
    assert sock.requests == []


def test_recv_exact_raises_if_connection_closes_early():
    sock = ChunkedSocket([b"abc", b""])

    with pytest.raises(EOFError, match="3 of 5 bytes"):
        recv_exact(sock, 5)


@pytest.mark.parametrize("length", [-1, 1.5, True])
def test_recv_exact_rejects_invalid_length(length):
    with pytest.raises(ValueError):
        recv_exact(ChunkedSocket([]), length)


def test_build_and_parse_hello():
    wire = build_hello("Alice", 5000)
    assert wire == "HELLO|Alice|5000"
    assert parse_hello(wire) == {
        "type": "HELLO",
        "username": "Alice",
        "tcp_port": 5000,
    }


def test_build_and_parse_msg_preserves_pipe_in_text():
    wire = build_msg("Bob", "A|B")
    assert wire == "MSG|Bob|A|B"
    assert parse_msg(wire)["text"] == "A|B"


def test_build_and_parse_file():
    wire = build_file("Bob", "report.txt", 42, 5001)
    assert wire == "FILE|Bob|report.txt|42|5001"
    assert parse_file(wire) == {
        "type": "FILE",
        "sender": "Bob",
        "filename": "report.txt",
        "size": 42,
        "tcp_port": 5001,
    }


def test_build_and_parse_bye():
    wire = build_bye("Alice")
    assert wire == "BYE|Alice"
    assert parse_bye(wire) == {"type": "BYE", "username": "Alice"}


@pytest.mark.parametrize(
    ("builder", "args"),
    [
        (build_hello, ("",)),
        (build_msg, ("", "hello")),
        (build_file, ("Bob", "a.txt", -1)),
        (build_bye, ("",)),
    ],
)
def test_invalid_required_fields(builder, args):
    with pytest.raises(ValueError):
        builder(*args)