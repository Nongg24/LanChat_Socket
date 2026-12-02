"""Tests for FileTransferManager and concurrent chat + file transfer."""

from __future__ import annotations

import hashlib
import os
import socket
import threading
import time
from pathlib import Path
from typing import List, Tuple

import pytest

from src.chat import ChatManager
from src.filetransfer import FileTransferManager, format_size, sanitize_filename
from src.peers import Peer


class FakeUI:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.system_msgs: List[str] = []
        self.error_msgs: List[str] = []
        self.chat_msgs: List[Tuple[str, str]] = []
        self.progress_events: List[Tuple[str, int, bool]] = []

    def show_system(self, msg: str) -> None:
        with self._lock:
            self.system_msgs.append(msg)

    def show_error(self, msg: str) -> None:
        with self._lock:
            self.error_msgs.append(msg)

    def show_chat(self, sender: str, msg: str) -> None:
        with self._lock:
            self.chat_msgs.append((sender, msg))

    def show_progress(self, filename: str, percent: int, done: bool = False) -> None:
        with self._lock:
            self.progress_events.append((filename, percent, done))


class StubDiscovery:
    def __init__(self) -> None:
        self._peers: dict[str, Peer] = {}

    def add_peer(self, peer: Peer) -> None:
        self._peers[peer.name.lower()] = peer

    def get_peer(self, query: str) -> Peer | None:
        return self._peers.get(query.strip().lower())


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _wait_until(predicate, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return bool(predicate())


def _start_receiver(ft: FileTransferManager):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(4)
    port = int(srv.getsockname()[1])
    received: List[Path | None] = []
    done = threading.Event()

    def _run() -> None:
        try:
            conn, _ = srv.accept()
            with conn:
                received.append(ft.receive_file(conn))
        finally:
            done.set()
            srv.close()

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    return Peer("Rx", "127.0.0.1", port), received, done, t


def test_format_size_and_sanitize_filename():
    assert format_size(0) == "0 B"
    assert format_size(2048) == "2.0 KB"
    assert sanitize_filename("../../secret/report.pdf") == "report.pdf"
    assert sanitize_filename(r"C:\Users\Quan\slides.pptx") == "slides.pptx"
    for bad in ("", ".", "..", "bad|name.txt", "line\nbreak.txt"):
        with pytest.raises(ValueError):
            sanitize_filename(bad)


@pytest.mark.parametrize(("name", "data"), [("empty.txt", b""), ("note.txt", b"Hello!\nLine 2\n")])
def test_small_and_empty_file_transfer(tmp_path: Path, name: str, data: bytes):
    src = tmp_path / name
    src.write_bytes(data)
    downloads = tmp_path / "downloads"
    ui_tx = FakeUI()
    ft_rx = FileTransferManager(ui=FakeUI(), downloads_dir=downloads)
    ft_tx = FileTransferManager(ui=ui_tx, downloads_dir=downloads)

    peer, received, done, t = _start_receiver(ft_rx)
    ft_tx.send_file(peer, src, "Alice", blocking=True)
    assert done.wait(timeout=3.0)
    t.join(timeout=1.0)

    saved = received[0]
    assert saved is not None and saved.parent == downloads and saved.name == name
    assert _sha256(saved) == _sha256(src)
    assert ui_tx.progress_events[-1][1:] == (100, True)


def test_large_file_transfer_hash_and_progress(tmp_path: Path):
    src = tmp_path / "large.bin"
    src.write_bytes(os.urandom(3 * 1024 * 1024 + 12345))
    downloads = tmp_path / "downloads"
    ui_tx = FakeUI()
    ft_rx = FileTransferManager(ui=FakeUI(), downloads_dir=downloads, chunk_size=32768)
    ft_tx = FileTransferManager(ui=ui_tx, downloads_dir=downloads, chunk_size=32768, progress_step=20)

    peer, received, done, t = _start_receiver(ft_rx)
    send_t = ft_tx.send_file(peer, src, "Alice")
    assert send_t is not None
    send_t.join(timeout=10.0)
    assert done.wait(timeout=5.0)
    t.join(timeout=1.0)

    saved = received[0]
    assert saved is not None and _sha256(saved) == _sha256(src)
    percents = [p for _, p, _ in ui_tx.progress_events]
    assert percents == sorted(percents) and ui_tx.progress_events[-1][1:] == (100, True)


def test_filename_collisions_create_numbered_copies(tmp_path: Path):
    downloads = tmp_path / "downloads"
    ft_rx = FileTransferManager(ui=FakeUI(), downloads_dir=downloads)
    ft_tx = FileTransferManager(ui=FakeUI(), downloads_dir=downloads)

    contents = [b"v1", b"v2", b"v3"]
    names: List[str] = []
    for idx, data in enumerate(contents):
        d = tmp_path / f"r{idx}"
        d.mkdir()
        src = d / "report.txt"
        src.write_bytes(data)
        peer, received, done, t = _start_receiver(ft_rx)
        ft_tx.send_file(peer, src, "Bob", blocking=True)
        assert done.wait(timeout=3.0)
        t.join(timeout=1.0)
        names.append(received[0].name)

    assert names == ["report.txt", "report (1).txt", "report (2).txt"]
    assert [(downloads / n).read_bytes() for n in names] == contents


def test_coalesced_header_and_fragmented_reads(tmp_path: Path):
    downloads = tmp_path / "downloads"
    ft_rx = FileTransferManager(ui=FakeUI(), downloads_dir=downloads, chunk_size=7)
    payload = b"0123456789abcdefghijklmnopqrstuvwxyz"
    wire = f"FILE|Bob|../../evil.bin|{len(payload)}\n".encode("utf-8") + payload

    class OneByteSocket:
        def __init__(self, raw: bytes) -> None:
            self._raw = raw
            self._pos = 0

        def settimeout(self, _t) -> None:
            pass

        def recv(self, _size: int) -> bytes:
            if self._pos >= len(self._raw):
                return b""
            b = self._raw[self._pos : self._pos + 1]
            self._pos += 1
            return b

    saved = ft_rx.receive_file(OneByteSocket(wire))
    assert saved is not None and saved.parent == downloads and saved.name == "evil.bin"
    assert saved.read_bytes() == payload


def test_concurrent_chat_while_sending_large_file(tmp_path: Path):
    big_file = tmp_path / "slides.bin"
    big_file.write_bytes(os.urandom(4 * 1024 * 1024))
    stop_event = threading.Event()
    ui_a, ui_b = FakeUI(), FakeUI()
    disc_a, disc_b = StubDiscovery(), StubDiscovery()

    ft_a = FileTransferManager(ui=ui_a, stop_event=stop_event, downloads_dir=tmp_path / "dl_a", chunk_size=16384)
    ft_b = FileTransferManager(ui=ui_b, stop_event=stop_event, downloads_dir=tmp_path / "dl_b", chunk_size=16384)
    chat_a = ChatManager("Alice", 0, disc_a, ui_a, stop_event, file_transfer=ft_a)
    chat_b = ChatManager("Bob", 0, disc_b, ui_b, stop_event, file_transfer=ft_b)

    disc_a.add_peer(Peer("Bob", "127.0.0.1", chat_b.bound_port, "online"))
    disc_b.add_peer(Peer("Alice", "127.0.0.1", chat_a.bound_port, "online"))

    t_a = threading.Thread(target=chat_a.accept_loop, daemon=True)
    t_b = threading.Thread(target=chat_b.accept_loop, daemon=True)
    try:
        t_a.start()
        t_b.start()

        chat_a.open_chat("Bob")
        chat_a.send_message("Starting transfer")
        send_t = ft_a.send_file(disc_a.get_peer("Bob"), big_file, "Alice")
        assert send_t is not None
        chat_a.send_message("Message while transferring")
        chat_a.send_message("Second message")

        send_t.join(timeout=10.0)
        assert _wait_until(
            lambda: any("Received 'slides.bin'" in s for s in ui_b.system_msgs)
            and ("Alice", "Second message") in ui_b.chat_msgs
        )
        assert _sha256(tmp_path / "dl_b" / "slides.bin") == _sha256(big_file)
        assert ("Alice", "Message while transferring") in ui_b.chat_msgs
    finally:
        stop_event.set()
        chat_a.shutdown()
        chat_b.shutdown()
        t_a.join(timeout=1.5)
        t_b.join(timeout=1.5)


def test_send_missing_file_and_directory_show_errors(tmp_path: Path):
    ui = FakeUI()
    ft = FileTransferManager(ui=ui, downloads_dir=tmp_path / "downloads")
    dummy = Peer("Bob", "127.0.0.1", 59999)

    assert ft.send_file(dummy, tmp_path / "missing.txt", "Alice") is None
    assert any("File not found" in e for e in ui.error_msgs)
    ui.error_msgs.clear()
    assert ft.send_file(dummy, tmp_path, "Alice") is None
    assert any("Not a regular file" in e for e in ui.error_msgs)


def test_interrupted_transfer_deletes_partial_file(tmp_path: Path):
    downloads = tmp_path / "downloads"
    ui_rx = FakeUI()
    ft_rx = FileTransferManager(ui=ui_rx, downloads_dir=downloads)
    peer, received, done, t = _start_receiver(ft_rx)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.connect((peer.ip, peer.tcp_port))
        s.sendall(b"FILE|Mallory|broken.bin|102400\n")
        s.sendall(b"x" * 8192)

    assert done.wait(timeout=3.0)
    t.join(timeout=1.0)
    assert received == [None]
    assert list(downloads.iterdir()) == []
    assert any("Partial file deleted" in e for e in ui_rx.error_msgs)


def test_cancelled_transfer_cleans_up_sender_and_receiver(tmp_path: Path):
    src = tmp_path / "cancel_me.bin"
    src.write_bytes(b"A" * (1024 * 1024))
    downloads = tmp_path / "downloads"
    stop_event = threading.Event()

    class CancellingUI(FakeUI):
        def show_progress(self, filename: str, percent: int, done: bool = False) -> None:
            super().show_progress(filename, percent, done=done)
            if not done and percent >= 10:
                stop_event.set()

    ui_tx = CancellingUI()
    ft_rx = FileTransferManager(ui=FakeUI(), stop_event=stop_event, downloads_dir=downloads, chunk_size=4096)
    ft_tx = FileTransferManager(ui=ui_tx, stop_event=stop_event, downloads_dir=downloads, chunk_size=4096, progress_step=10)

    peer, received, done, t = _start_receiver(ft_rx)
    send_t = ft_tx.send_file(peer, src, "Alice")
    assert send_t is not None
    send_t.join(timeout=3.0)
    assert done.wait(timeout=3.0)
    t.join(timeout=1.0)

    assert received == [None]
    assert list(downloads.iterdir()) == []
    assert any("cancelled" in e.lower() for e in ui_tx.error_msgs)


def test_send_to_offline_peer_reports_error_cleanly(tmp_path: Path):
    src = tmp_path / "hello.txt"
    src.write_text("hi", encoding="utf-8")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        closed_port = int(s.getsockname()[1])

    ui = FakeUI()
    ft = FileTransferManager(ui=ui, downloads_dir=tmp_path / "downloads", connect_timeout=0.5)
    ft.send_file(Peer("Ghost", "127.0.0.1", closed_port), src, "Alice", blocking=True)
    assert any("Ghost" in e and "unavailable" in e for e in ui.error_msgs)
