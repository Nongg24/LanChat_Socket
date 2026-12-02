"""Tests for PeerTable and UDP DiscoveryManager."""

from __future__ import annotations

import errno
import socket
import threading
import time
from typing import List, Tuple

import pytest

from src.discovery import DiscoveryManager
from src.peers import PeerTable


class FakeUI:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.system_msgs: List[str] = []
        self.error_msgs: List[str] = []
        self.messages: List[str] = []

    def show_system(self, msg: str) -> None:
        with self._lock:
            self.system_msgs.append(msg)

    def show_error(self, msg: str) -> None:
        with self._lock:
            self.error_msgs.append(msg)

    def show_message(self, text: str) -> None:
        with self._lock:
            self.messages.append(text)


def _free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_until(predicate, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return bool(predicate())


def test_peer_table_online_status_change_and_timeout_notices():
    now = [100.0]
    ui = FakeUI()
    table = PeerTable(ui=ui, timeout=10.0, time_fn=lambda: now[0])

    assert table.update("Minh", "192.168.1.12", 5001, "online") is True
    assert any("Minh (192.168.1.12) is now online" in m for m in ui.system_msgs)

    now[0] = 105.0
    assert table.update("Minh", "192.168.1.12", 5001, "away") is False
    assert any("Minh is now away" in m for m in ui.system_msgs)

    now[0] = 114.9
    assert len(table.list_peers()) == 1

    now[0] = 115.0
    assert [p.name for p in table.remove_expired()] == ["Minh"]
    assert len(table) == 0
    assert any("Minh (192.168.1.12) went offline" in m for m in ui.system_msgs)


def test_peer_table_lookup_by_name_and_list_number():
    table = PeerTable(timeout=10.0, time_fn=lambda: 0.0)
    table.update("Huy", "192.168.1.20", 5003, "online")
    table.update("Minh", "192.168.1.12", 5001, "online")
    table.update("Lan", "192.168.1.15", 5002, "away")

    lines = table.format_list().splitlines()
    assert ["1. Huy" in lines[0], "2. Lan" in lines[1], "3. Minh" in lines[2]] == [True, True, True]
    assert table.get_peer("2").name == "Lan"
    assert table.get_peer("lan").ip == "192.168.1.15"
    assert table.get_peer("99") is None
    assert table.get_peer("unknown") is None

    # Adding a peer after /list must not shift previously displayed numbers
    table.update("An", "192.168.1.10", 5004, "online")
    assert table.get_peer("1").name == "Huy"


def test_peer_table_thread_safety():
    table = PeerTable(timeout=10.0)
    errors: List[Exception] = []

    def writer(idx: int) -> None:
        try:
            for r in range(50):
                table.update(f"Peer{idx}", f"10.0.0.{idx + 1}", 5000 + idx, "online" if r % 2 == 0 else "away")
        except Exception as exc:
            errors.append(exc)

    def reader() -> None:
        try:
            for _ in range(50):
                table.list_peers()
                table.format_list()
                table.get_peer("1")
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=writer, args=(i,)) for i in range(4)] + [threading.Thread(target=reader) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert len(table) == 4


def test_three_local_instances_discover_status_and_expire():
    udp_port = _free_udp_port()
    stop_ab, stop_c = threading.Event(), threading.Event()
    ui_a, ui_b, ui_c = FakeUI(), FakeUI(), FakeUI()

    mgr_a = DiscoveryManager("Alice", 5101, "127.255.255.255", ui_a, stop_ab, udp_port=udp_port, broadcast_interval=0.1, peer_timeout=0.6)
    mgr_b = DiscoveryManager("Bob", 5102, "127.255.255.255", ui_b, stop_ab, udp_port=udp_port, broadcast_interval=0.1, peer_timeout=0.6)
    mgr_c = DiscoveryManager("Charlie", 5103, "127.255.255.255", ui_c, stop_c, udp_port=udp_port, broadcast_interval=0.1, peer_timeout=0.6)

    threads = [
        threading.Thread(target=fn, daemon=True)
        for mgr in (mgr_a, mgr_b, mgr_c)
        for fn in (mgr.broadcast_loop, mgr.listen_loop)
    ]
    try:
        for t in threads:
            t.start()

        assert _wait_until(
            lambda: {p.name for p in mgr_a.get_online_peers()} == {"Bob", "Charlie"}
            and {p.name for p in mgr_b.get_online_peers()} == {"Alice", "Charlie"}
            and {p.name for p in mgr_c.get_online_peers()} == {"Alice", "Bob"}
        )
        assert mgr_a.get_peer("Alice") is None

        mgr_b.set_status("away")
        assert _wait_until(lambda: mgr_a.get_peer("Bob") is not None and mgr_a.get_peer("Bob").status == "away")

        mgr_a.show_online_users()
        assert any("Bob" in m and "away" in m for m in ui_a.messages)

        stop_c.set()
        mgr_c.shutdown()
        assert _wait_until(lambda: mgr_a.get_peer("Charlie") is None and mgr_b.get_peer("Charlie") is None)
        assert any("Charlie" in m and "went offline" in m for m in ui_a.system_msgs)
    finally:
        stop_c.set()
        stop_ab.set()
        for mgr in (mgr_c, mgr_b, mgr_a):
            mgr.shutdown()
        for t in threads:
            t.join(timeout=1.5)


def test_discovery_ignores_malformed_udp_packets():
    mgr = DiscoveryManager("Alice", 5101, "127.255.255.255", FakeUI(), udp_port=_free_udp_port())
    try:
        for pkt in (b"\xff\xfe", b"GARBAGE|1|2", b"HELLO|Bob|5200", b"HELLO|Bob|5200|busy", b"HELLO|Alice|5101|online"):
            assert mgr._handle_packet(pkt, "127.0.0.1") is False
        assert len(mgr.get_online_peers()) == 0
    finally:
        mgr.shutdown()


def test_discovery_offline_fallback_broadcast_to_127_255_255_255():
    udp_port = _free_udp_port()
    ui = FakeUI()
    mgr = DiscoveryManager("Alice", 5101, "255.255.255.255", ui, udp_port=udp_port)

    class FallbackSocket:
        def __init__(self, real_sock: socket.socket) -> None:
            self._real = real_sock
            self.targets: List[Tuple[str, int]] = []

        def sendto(self, data: bytes, addr: Tuple[str, int]) -> int:
            self.targets.append(addr)
            if addr[0] == "255.255.255.255":
                raise OSError(errno.ENETUNREACH, "Network is unreachable")
            return self._real.sendto(data, addr)

        def close(self) -> None:
            self._real.close()

    try:
        wrapper = FallbackSocket(mgr._send_sock)
        mgr._send_sock = wrapper  # type: ignore[assignment]
        assert mgr.send_presence() is True
        assert ("255.255.255.255", udp_port) in wrapper.targets
        assert ("127.255.255.255", udp_port) in wrapper.targets
        assert any("127.255.255.255" in m for m in ui.system_msgs)
    finally:
        mgr.shutdown()


def test_discovery_bind_failure_shows_firewall_hint(monkeypatch):
    ui = FakeUI()

    class FailingSocket:
        def setsockopt(self, *a, **kw):
            pass

        def settimeout(self, *a, **kw):
            pass

        def bind(self, *a, **kw):
            raise OSError(errno.EACCES, "Permission denied")

        def close(self):
            pass

    monkeypatch.setattr("src.discovery.socket.socket", lambda *a, **kw: FailingSocket())
    with pytest.raises(OSError):
        DiscoveryManager("Alice", 5101, "255.255.255.255", ui, udp_port=9999)
    assert any("Firewall" in msg for msg in ui.error_msgs)
