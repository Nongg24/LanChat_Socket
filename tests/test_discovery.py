"""Kiểm tra PeerTable và tìm kiếm người dùng qua UDP."""

import socket
import threading
import time

from src.discovery import DiscoveryManager
from src.peers import PeerTable


class FakeUI:
    def __init__(self):
        self.lock = threading.Lock()
        self.systems = []
        self.errors = []
        self.messages = []

    def show_system(self, msg):
        with self.lock:
            self.systems.append(msg)

    def show_error(self, msg):
        with self.lock:
            self.errors.append(msg)

    def show_message(self, msg):
        with self.lock:
            self.messages.append(msg)


def _free_udp_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("", 0))
        return s.getsockname()[1]


def _wait_until(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return cond()


def test_peer_table_notices_lookup_and_timeout():
    ui = FakeUI()
    table = PeerTable(ui=ui, timeout=0.15)

    table.update("Minh", "127.0.0.1", 5002, "online")
    table.update("An", "127.0.0.1", 5001, "away")
    assert any("Minh (127.0.0.1) is now online" in m for m in ui.systems)

    lines = table.format_list().splitlines()
    assert "1. An" in lines[0] and "2. Minh" in lines[1]
    assert table.get_peer("2").name == "Minh"
    assert table.get_peer("an").ip == "127.0.0.1"

    table.update("Minh", "127.0.0.1", 5002, "away")
    assert any("Minh is now away" in m for m in ui.systems)

    time.sleep(0.2)
    assert len(table.list_peers()) == 0
    assert any("went offline" in m for m in ui.systems)


def test_local_udp_discovery_and_status_change():
    udp_port = _free_udp_port()
    stop_a = threading.Event()
    stop_b = threading.Event()
    ui_a, ui_b = FakeUI(), FakeUI()

    a = DiscoveryManager("Alice", 5101, "127.255.255.255", ui_a, stop_a, udp_port=udp_port, broadcast_interval=0.1, peer_timeout=0.5)
    b = DiscoveryManager("Bob", 5102, "127.255.255.255", ui_b, stop_b, udp_port=udp_port, broadcast_interval=0.1, peer_timeout=0.5)

    threads = [
        threading.Thread(target=fn, daemon=True)
        for mgr in (a, b)
        for fn in (mgr.broadcast_loop, mgr.listen_loop)
    ]
    try:
        for t in threads:
            t.start()

        assert _wait_until(lambda: a.get_peer("Bob") is not None and b.get_peer("Alice") is not None)
        b.set_status("away")
        assert _wait_until(lambda: a.get_peer("Bob") and a.get_peer("Bob").status == "away")

        stop_b.set()
        b.shutdown()
        assert _wait_until(lambda: a.get_peer("Bob") is None)
    finally:
        stop_a.set()
        stop_b.set()
        a.shutdown()
        b.shutdown()
        for t in threads:
            t.join(timeout=1.0)


def test_ignore_malformed_and_own_packets():
    mgr = DiscoveryManager("Alice", 5101, "127.255.255.255", FakeUI(), udp_port=_free_udp_port())
    try:
        for pkt in (b"GARBAGE", b"HELLO|Bob|5002|bad", b"HELLO|Alice|5101|online"):
            assert mgr._handle_packet(pkt, "127.0.0.1") is False
        assert mgr.get_online_peers() == []
    finally:
        mgr.shutdown()
