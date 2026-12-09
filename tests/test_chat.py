"""Kiểm tra chat TCP hai chiều, chuyển nhiều người, lịch sử, tin chưa đọc và xử lý lỗi."""

import socket
import threading
import time

from src.chat import ChatManager
from src.peers import PeerTable


class FakeUI:
    def __init__(self):
        self.lock = threading.Lock()
        self.systems = []
        self.errors = []
        self.chats = []

    def show_system(self, msg):
        with self.lock:
            self.systems.append(msg)

    def show_error(self, msg):
        with self.lock:
            self.errors.append(msg)

    def show_chat(self, sender, msg):
        with self.lock:
            self.chats.append((sender, msg))


def _wait_until(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def _start_nodes(*names):
    stop = threading.Event()
    nodes = {}
    threads = []

    for name in names:
        ui = FakeUI()
        peers = PeerTable(timeout=30.0)
        chat = ChatManager(name, 0, peers, ui, stop)
        nodes[name] = (chat, ui, peers)

    for name, (chat, _ui, peers) in nodes.items():
        for other_name, (other_chat, _other_ui, _other_peers) in nodes.items():
            if other_name != name:
                peers.update(other_name, "127.0.0.1", other_chat.bound_port)
        t = threading.Thread(target=chat.accept_loop, daemon=True)
        t.start()
        threads.append(t)

    def cleanup():
        stop.set()
        for chat, _ui, _peers in nodes.values():
            chat.shutdown()
        for t in threads:
            t.join(timeout=1.0)

    return nodes, cleanup


def test_two_users_chat_both_directions():
    nodes, cleanup = _start_nodes("Alice", "Bob")
    try:
        alice, ui_a, _ = nodes["Alice"]
        bob, ui_b, _ = nodes["Bob"]

        alice.open_chat("Bob")
        alice.send_message("Hello Bob|1")
        assert _wait_until(lambda: ("Alice", "Hello Bob|1") in ui_b.chats)

        bob.open_chat("Alice")
        bob.send_message("Hi Alice!")
        assert _wait_until(lambda: ("Bob", "Hi Alice!") in ui_a.chats)
        assert alice.histories["bob"] == [("Alice", "Hello Bob|1"), ("Bob", "Hi Alice!")]
    finally:
        cleanup()


def test_chat_by_list_number_and_leave():
    nodes, cleanup = _start_nodes("Alice", "Bob")
    try:
        alice, ui_a, peers_a = nodes["Alice"]
        bob, ui_b, _ = nodes["Bob"]

        assert len(peers_a.list_peers()) == 1
        alice.open_chat("1")
        alice.send_message("Ping")
        assert _wait_until(lambda: ("Alice", "Ping") in ui_b.chats)

        alice.leave_chat()
        assert alice.current_peer is None
        assert _wait_until(lambda: any("Alice left the chat." in m for m in ui_b.systems))

        alice.send_message("After leave")
        assert any("No active chat" in e for e in ui_a.errors)
    finally:
        cleanup()


def test_multi_peer_unread_and_switch_history():
    nodes, cleanup = _start_nodes("Alice", "Bob", "Charlie")
    try:
        alice, _ui_a, _ = nodes["Alice"]
        bob, ui_b, _ = nodes["Bob"]
        charlie, ui_c, _ = nodes["Charlie"]

        bob.open_chat("Alice")
        charlie.open_chat("Bob")
        charlie.send_message("Tin 1")
        charlie.send_message("Tin 2")

        assert _wait_until(lambda: bob.unread.get("charlie") == 2)
        assert ("Charlie", "Tin 1") not in ui_b.chats

        bob.open_chat("Charlie")
        assert bob.unread["charlie"] == 0
        assert ("Charlie", "Tin 1") in ui_b.chats and ("Charlie", "Tin 2") in ui_b.chats

        bob.send_message("OK Charlie")
        assert _wait_until(lambda: ("Bob", "OK Charlie") in ui_c.chats)

        alice.open_chat("Bob")
        alice.send_message("Ping Bob")
        assert _wait_until(lambda: bob.unread.get("alice") == 1)
    finally:
        cleanup()


def test_offline_peer_and_abrupt_disconnect():
    nodes, cleanup = _start_nodes("Alice", "Bob")
    try:
        alice, ui_a, peers_a = nodes["Alice"]
        _bob, ui_b, _ = nodes["Bob"]

        alice.open_chat("Nobody")
        assert any("not online" in e for e in ui_a.errors)

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            closed_port = s.getsockname()[1]
        peers_a.update("Ghost", "127.0.0.1", closed_port)
        alice.open_chat("Ghost")
        assert any("Could not connect to Ghost" in e for e in ui_a.errors)

        alice.open_chat("Bob")
        alice.send_message("Before drop")
        assert _wait_until(lambda: ("Alice", "Before drop") in ui_b.chats)

        from src.chat import _close_sock
        _close_sock(alice.conns["bob"])
        assert _wait_until(lambda: any("Alice disconnected." in m for m in ui_b.systems))
    finally:
        cleanup()
