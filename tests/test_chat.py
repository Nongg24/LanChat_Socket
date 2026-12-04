"""Tests for multi-peer TCP chat, histories, unread notices, and error handling."""

from __future__ import annotations

import socket
import threading
import time
from typing import List, Tuple

from src.chat import ChatManager
from src.config import MAX_HEADER_LINE_BYTES
from src.peers import Peer, PeerTable


class FakeUI:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.system_msgs: List[str] = []
        self.error_msgs: List[str] = []
        self.chat_msgs: List[Tuple[str, str]] = []

    def show_system(self, msg: str) -> None:
        with self._lock:
            self.system_msgs.append(msg)

    def show_error(self, msg: str) -> None:
        with self._lock:
            self.error_msgs.append(msg)

    def show_chat(self, sender: str, msg: str) -> None:
        with self._lock:
            self.chat_msgs.append((sender, msg))


def _wait_until(predicate, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return bool(predicate())


def _start_nodes(*names: str):
    stop_event = threading.Event()
    nodes = {}
    threads = []

    for name in names:
        ui = FakeUI()
        peers = PeerTable(timeout=30.0)
        chat = ChatManager(name, 0, peers, ui, stop_event)
        nodes[name] = (chat, ui, peers)

    for name, (chat, _ui, peers) in nodes.items():
        for other_name, (other_chat, _other_ui, _other_peers) in nodes.items():
            if other_name != name:
                peers.update(other_name, "127.0.0.1", other_chat.bound_port, "online")
        t = threading.Thread(target=chat.accept_loop, daemon=True)
        t.start()
        threads.append(t)

    def cleanup() -> None:
        stop_event.set()
        for chat, _ui, _peers in nodes.values():
            chat.shutdown()
        for t in threads:
            t.join(timeout=1.5)

    return nodes, cleanup


def test_two_users_chat_both_directions():
    nodes, cleanup = _start_nodes("Alice", "Bob")
    try:
        alice, ui_a, _ = nodes["Alice"]
        bob, ui_b, _ = nodes["Bob"]

        alice.open_chat("Bob")
        alice.send_message("Hello Bob|1")
        assert _wait_until(lambda: ("Alice", "Hello Bob|1") in ui_b.chat_msgs)

        bob.open_chat("Alice")
        bob.send_message("Hi Alice!")
        assert _wait_until(lambda: ("Bob", "Hi Alice!") in ui_a.chat_msgs)

        assert alice.get_history("Bob") == [("Alice", "Hello Bob|1"), ("Bob", "Hi Alice!")]
        assert bob.get_history("Alice") == [("Alice", "Hello Bob|1"), ("Bob", "Hi Alice!")]
    finally:
        cleanup()


def test_open_chat_by_list_number_and_leave():
    nodes, cleanup = _start_nodes("Alice", "Bob")
    try:
        alice, ui_a, peers_a = nodes["Alice"]
        bob, ui_b, _ = nodes["Bob"]

        assert len(peers_a.list_peers()) == 1  # Snapshot 1 -> Bob
        alice.open_chat("1")
        assert alice.get_current_peer().name == "Bob"

        alice.send_message("Quick ping")
        assert _wait_until(lambda: ("Alice", "Quick ping") in ui_b.chat_msgs)

        alice.leave_chat()
        assert alice.get_current_peer() is None
        assert any("Left chat with Bob." in m for m in ui_a.system_msgs)
        assert _wait_until(lambda: any("Alice left the chat." in m for m in ui_b.system_msgs))

        alice.send_message("After leave")
        assert any("No active chat" in e for e in ui_a.error_msgs)

        alice.leave_chat()
        assert any("Not currently in a chat." in m for m in ui_a.system_msgs)
    finally:
        cleanup()


def test_multiple_peers_unread_notifications_and_switching():
    nodes, cleanup = _start_nodes("Alice", "Bob", "Charlie")
    try:
        alice, ui_a, _ = nodes["Alice"]
        bob, ui_b, _ = nodes["Bob"]
        charlie, ui_c, _ = nodes["Charlie"]

        bob.open_chat("Alice")
        bob.send_message("Hi Alice")
        assert _wait_until(lambda: ("Bob", "Hi Alice") in ui_a.chat_msgs)

        charlie.open_chat("Bob")
        charlie.send_message("Hey Bob 1")
        charlie.send_message("Hey Bob 2")

        assert _wait_until(lambda: bob.get_unread_count("Charlie") == 2)
        assert any("(1 unread)" in m for m in ui_b.system_msgs)
        assert any("(2 unread)" in m for m in ui_b.system_msgs)
        assert ("Charlie", "Hey Bob 1") not in ui_b.chat_msgs

        bob.open_chat("Charlie")
        assert bob.get_unread_count("Charlie") == 0
        assert ("Charlie", "Hey Bob 1") in ui_b.chat_msgs
        assert ("Charlie", "Hey Bob 2") in ui_b.chat_msgs

        bob.send_message("Reply to Charlie")
        assert _wait_until(lambda: ("Bob", "Reply to Charlie") in ui_c.chat_msgs)

        alice.open_chat("Bob")
        alice.send_message("Ping while you talk to Charlie")
        assert _wait_until(lambda: bob.get_unread_count("Alice") == 1)
        assert any("New message from Alice (1 unread)" in m for m in ui_b.system_msgs)

        bob.open_chat("Alice")
        assert bob.get_unread_count("Alice") == 0
        assert ("Alice", "Ping while you talk to Charlie") in ui_b.chat_msgs
    finally:
        cleanup()


def test_connect_to_offline_or_refused_peer():
    ui = FakeUI()
    peers = PeerTable(timeout=30.0)
    chat = ChatManager("Alice", 0, peers, ui)
    try:
        chat.open_chat("Nobody")
        assert any("not online" in e for e in ui.error_msgs)

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            closed_port = int(s.getsockname()[1])

        peers.update("Ghost", "127.0.0.1", closed_port, "online")
        chat.open_chat("Ghost")
        assert any("Could not connect to Ghost" in e for e in ui.error_msgs)
        assert chat.get_current_peer() is None
    finally:
        chat.shutdown()


def test_connect_timeout_reports_error(monkeypatch):
    ui = FakeUI()
    peers = PeerTable(timeout=30.0)
    peers.update("SlowPeer", "127.0.0.1", 59998, "online")
    chat = ChatManager("Alice", 0, peers, ui)

    def fail_timeout(self, _addr):
        raise socket.timeout("timed out")

    monkeypatch.setattr(socket.socket, "connect", fail_timeout)
    try:
        chat.open_chat("SlowPeer")
        assert any("timed out" in e for e in ui.error_msgs)
        assert chat.get_current_peer() is None
    finally:
        chat.shutdown()


def test_peer_abrupt_disconnect_and_malformed_payload():
    nodes, cleanup = _start_nodes("Alice", "Bob")
    try:
        alice, _ui_a, _ = nodes["Alice"]
        bob, ui_b, _ = nodes["Bob"]

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
            raw.connect(("127.0.0.1", bob.bound_port))
            raw.sendall(b"BROKEN|payload\n")
        assert _wait_until(lambda: any("Invalid TCP message" in e for e in ui_b.error_msgs))

        alice.open_chat("Bob")
        alice.send_message("Before crash")
        assert _wait_until(lambda: ("Alice", "Before crash") in ui_b.chat_msgs)

        # Simulate abrupt crash of Alice's active TCP socket without sending BYE
        alice._close(alice._conns["bob"])
        assert _wait_until(lambda: sum("Alice disconnected." in m for m in ui_b.system_msgs) == 1)
    finally:
        cleanup()


def test_oversized_header_line_handled_cleanly():
    nodes, cleanup = _start_nodes("Alice", "Bob")
    try:
        alice, _ui_a, _ = nodes["Alice"]
        bob, ui_b, _ = nodes["Bob"]

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
            raw.connect(("127.0.0.1", bob.bound_port))
            raw.sendall(b"A" * (MAX_HEADER_LINE_BYTES + 10))
        assert _wait_until(lambda: any("Invalid TCP framing" in e for e in ui_b.error_msgs))

        # Acceptor remains healthy for subsequent chat connections
        alice.open_chat("Bob")
        alice.send_message("Still works")
        assert _wait_until(lambda: ("Alice", "Still works") in ui_b.chat_msgs)
    finally:
        cleanup()


def test_send_message_rejects_newline_without_dropping_connection():
    nodes, cleanup = _start_nodes("Alice", "Bob")
    try:
        alice, ui_a, _ = nodes["Alice"]
        _bob, ui_b, _ = nodes["Bob"]

        alice.open_chat("Bob")
        alice.send_message("bad\nline")
        assert any("Invalid message" in e for e in ui_a.error_msgs)

        alice.send_message("good line")
        assert _wait_until(lambda: ("Alice", "good line") in ui_b.chat_msgs)
    finally:
        cleanup()
