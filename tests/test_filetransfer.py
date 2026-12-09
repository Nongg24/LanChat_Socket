"""Kiểm tra gửi/nhận file qua TCP, xóa file lỗi và chat song song khi gửi file."""

import os
import socket
import threading
import time

from src.chat import ChatManager
from src.filetransfer import FileTransferManager
from src.peers import Peer, PeerTable


class FakeUI:
    def __init__(self):
        self.lock = threading.Lock()
        self.systems = []
        self.errors = []
        self.chats = []
        self.progress = []

    def show_system(self, msg):
        with self.lock:
            self.systems.append(msg)

    def show_error(self, msg):
        with self.lock:
            self.errors.append(msg)

    def show_chat(self, sender, msg):
        with self.lock:
            self.chats.append((sender, msg))

    def show_progress(self, filename, percent, done=False):
        with self.lock:
            self.progress.append((filename, percent, done))


def _wait_until(cond, timeout=4.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def _start_receiver(ft):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(2)
    port = srv.getsockname()[1]
    result = []
    done = threading.Event()

    def run():
        try:
            conn, _ = srv.accept()
            with conn:
                result.append(ft.receive_file(conn))
        finally:
            done.set()
            srv.close()

    threading.Thread(target=run, daemon=True).start()
    return Peer("Rx", "127.0.0.1", port), result, done


def test_send_and_receive_file_integrity(tmp_path):
    src = tmp_path / "hello.txt"
    src.write_bytes(b"Hello LanChat!\nLine 2\n")
    dl = tmp_path / "downloads"

    ui_tx = FakeUI()
    ft_rx = FileTransferManager(ui=FakeUI(), downloads_dir=dl)
    ft_tx = FileTransferManager(ui=ui_tx, downloads_dir=dl)

    peer, result, done = _start_receiver(ft_rx)
    t = ft_tx.send_file(peer, str(src), "Alice")
    t.join(timeout=3.0)
    assert done.wait(timeout=3.0)

    saved = result[0]
    assert saved is not None
    assert open(saved, "rb").read() == src.read_bytes()
    assert ui_tx.progress[-1][1:] == (100, True)


def test_interrupted_transfer_deletes_partial_file(tmp_path):
    dl = tmp_path / "downloads"
    ui_rx = FakeUI()
    ft_rx = FileTransferManager(ui=ui_rx, downloads_dir=dl)
    peer, result, done = _start_receiver(ft_rx)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.connect((peer.ip, peer.tcp_port))
        s.sendall(b"FILE|Mallory|broken.bin|50000\n")
        s.sendall(b"x" * 1000)

    assert done.wait(timeout=3.0)
    assert result == [None]
    assert os.listdir(dl) == []
    assert any("Partial file deleted" in e for e in ui_rx.errors)


def test_concurrent_chat_during_large_file_transfer(tmp_path):
    big = tmp_path / "slides.bin"
    big.write_bytes(os.urandom(1024 * 1024))
    stop = threading.Event()
    ui_a, ui_b = FakeUI(), FakeUI()
    peers_a, peers_b = PeerTable(), PeerTable()

    ft_a = FileTransferManager(ui=ui_a, stop_event=stop, downloads_dir=tmp_path / "dl_a", chunk_size=16384)
    ft_b = FileTransferManager(ui=ui_b, stop_event=stop, downloads_dir=tmp_path / "dl_b", chunk_size=16384)
    chat_a = ChatManager("Alice", 0, peers_a, ui_a, stop, file_transfer=ft_a)
    chat_b = ChatManager("Bob", 0, peers_b, ui_b, stop, file_transfer=ft_b)

    peers_a.update("Bob", "127.0.0.1", chat_b.bound_port)
    peers_b.update("Alice", "127.0.0.1", chat_a.bound_port)
    ta = threading.Thread(target=chat_a.accept_loop, daemon=True)
    tb = threading.Thread(target=chat_b.accept_loop, daemon=True)
    try:
        ta.start()
        tb.start()

        chat_a.open_chat("Bob")
        t = ft_a.send_file(peers_a.get_peer("Bob"), str(big), "Alice")
        chat_a.send_message("Tin nhan giua luc gui file")
        t.join(timeout=5.0)

        assert _wait_until(
            lambda: ("Alice", "Tin nhan giua luc gui file") in ui_b.chats
            and any("Received 'slides.bin'" in m for m in ui_b.systems)
        )
        assert (tmp_path / "dl_b" / "slides.bin").read_bytes() == big.read_bytes()
    finally:
        stop.set()
        chat_a.shutdown()
        chat_b.shutdown()
        ta.join(timeout=1.0)
        tb.join(timeout=1.0)


def test_missing_file_shows_error(tmp_path):
    ui = FakeUI()
    ft = FileTransferManager(ui=ui, downloads_dir=tmp_path)
    assert ft.send_file(Peer("Bob", "127.0.0.1", 59999), str(tmp_path / "nope.txt"), "Alice") is None
    assert any("File not found" in e for e in ui.errors)
