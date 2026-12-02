"""UDP peer discovery and online-status presence manager."""

from __future__ import annotations

import socket
import threading
from typing import Any, List, Optional

from src.config import (
    BROADCAST_INTERVAL,
    DEFAULT_BROADCAST_ADDR,
    DEFAULT_STATUS,
    DEFAULT_UDP_PORT,
    FALLBACK_BROADCAST_ADDR,
    PEER_TIMEOUT,
    UDP_BUFFER_SIZE,
    UDP_LISTEN_TIMEOUT,
    VALID_STATUSES,
)
from src.peers import Peer, PeerTable
from src.protocol import build_hello, parse_hello


class DiscoveryManager:
    """Broadcasts presence via UDP and maintains the online peer table."""

    def __init__(
        self,
        name: str,
        tcp_port: int,
        bcast_addr: str = DEFAULT_BROADCAST_ADDR,
        ui: Any = None,
        stop_event: Optional[threading.Event] = None,
        *,
        udp_port: int = DEFAULT_UDP_PORT,
        broadcast_interval: float = BROADCAST_INTERVAL,
        peer_timeout: float = PEER_TIMEOUT,
    ) -> None:
        self.name = name.strip()
        self.tcp_port = int(tcp_port)
        self.bcast_addr = bcast_addr.strip()
        self.ui = ui
        self.stop_event = stop_event or threading.Event()
        self.udp_port = int(udp_port)
        self.broadcast_interval = float(broadcast_interval)
        self.peers = PeerTable(ui=ui, timeout=peer_timeout)

        self._lock = threading.Lock()
        self._status = DEFAULT_STATUS
        self._fallback_warned = False
        self._error_warned = False
        self._closed = False

        self._listen_sock = self._bind_listen_socket()
        self._send_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._send_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

    def _ui_call(self, method: str, msg: str) -> None:
        fn = getattr(self.ui, method, None)
        if fn is not None:
            fn(msg)

    def _bind_listen_socket(self) -> socket.socket:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                try:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except OSError:
                    pass
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.settimeout(UDP_LISTEN_TIMEOUT)
            sock.bind(("", self.udp_port))
            return sock
        except OSError as exc:
            sock.close()
            self._ui_call(
                "show_error",
                f"Failed to bind UDP port {self.udp_port}: {exc}. "
                "Allow Python through Windows Firewall and check for port conflicts.",
            )
            raise

    def get_status(self) -> str:
        with self._lock:
            return self._status

    def set_status(self, status: str) -> None:
        normalized = status.strip().lower()
        if normalized not in VALID_STATUSES:
            self._ui_call("show_error", "Usage: /status <online|away>")
            raise ValueError(f"status must be one of {VALID_STATUSES}")
        with self._lock:
            self._status = normalized
        self._ui_call("show_system", f"Status set to {normalized}")
        self.send_presence()

    def send_presence(self) -> bool:
        payload = build_hello(self.name, self.tcp_port, self.get_status()).encode("utf-8")
        notice: Optional[tuple[str, str]] = None
        ok = False

        with self._lock:
            if self._closed:
                return False
            try:
                self._send_sock.sendto(payload, (self.bcast_addr, self.udp_port))
                self._fallback_warned = False
                self._error_warned = False
                ok = True
            except OSError as exc:
                if self.stop_event.is_set() or self._closed:
                    return False
                if self.bcast_addr != FALLBACK_BROADCAST_ADDR:
                    try:
                        self._send_sock.sendto(payload, (FALLBACK_BROADCAST_ADDR, self.udp_port))
                        if not self._fallback_warned:
                            notice = (
                                "show_system",
                                f"Broadcast to {self.bcast_addr} failed ({exc}); using {FALLBACK_BROADCAST_ADDR} (offline mode).",
                            )
                            self._fallback_warned = True
                        ok = True
                    except OSError as fb_exc:
                        if not self._error_warned:
                            notice = ("show_error", f"UDP broadcast failed ({fb_exc}). Check Windows Firewall or use --bcast 127.255.255.255.")
                            self._error_warned = True
                elif not self._error_warned:
                    notice = ("show_error", f"UDP broadcast to {self.bcast_addr}:{self.udp_port} failed: {exc}")
                    self._error_warned = True

        if notice is not None:
            self._ui_call(*notice)
        return ok

    def broadcast_loop(self) -> None:
        while not self.stop_event.is_set():
            self.send_presence()
            if self.stop_event.wait(self.broadcast_interval):
                break

    def _handle_packet(self, data: bytes, sender_ip: str) -> bool:
        try:
            parsed = parse_hello(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, TypeError):
            return False

        if parsed["username"] == self.name and parsed["tcp_port"] == self.tcp_port:
            return False

        self.peers.update(parsed["username"], sender_ip, parsed["tcp_port"], parsed["status"])
        return True

    def listen_loop(self) -> None:
        while not self.stop_event.is_set():
            self.peers.remove_expired()
            try:
                data, addr = self._listen_sock.recvfrom(UDP_BUFFER_SIZE)
            except (socket.timeout, ConnectionResetError):
                continue
            except OSError:
                if self.stop_event.is_set() or self._closed:
                    break
                continue
            self._handle_packet(data, addr[0])

    def show_online_users(self) -> None:
        text = self.peers.format_list()
        if text:
            self._ui_call("show_message", text)
        else:
            self._ui_call("show_system", "No other users online.")

    def get_peer(self, query: str) -> Optional[Peer]:
        return self.peers.get_peer(query)

    def get_online_peers(self) -> List[Peer]:
        return self.peers.list_peers()

    def shutdown(self) -> None:
        with self._lock:
            self._closed = True
        for sock in (self._send_sock, self._listen_sock):
            try:
                sock.close()
            except OSError:
                pass
