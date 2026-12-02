"""Thread-safe online peer list with timeout expiration and console notices."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field, replace
from typing import Any, Callable, List, Optional

from src.config import DEFAULT_STATUS, PEER_TIMEOUT


@dataclass
class Peer:
    name: str
    ip: str
    tcp_port: int
    status: str = DEFAULT_STATUS
    last_seen: float = field(default_factory=time.monotonic)


class PeerTable:
    """Thread-safe directory of online peers protected by a mutex lock."""

    def __init__(
        self,
        ui: Any = None,
        timeout: float = PEER_TIMEOUT,
        time_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        self._ui = ui
        self._timeout = float(timeout)
        self._time_fn = time_fn
        self._lock = threading.Lock()
        self._peers: dict[str, Peer] = {}
        self._last_order: list[str] = []

    def _notify(self, msg: str) -> None:
        if self._ui is not None and hasattr(self._ui, "show_system"):
            self._ui.show_system(msg)

    def _sorted_items(self) -> list[tuple[str, Peer]]:
        return sorted(self._peers.items(), key=lambda kv: (kv[1].name.lower(), kv[1].ip, kv[1].tcp_port))

    def update(self, name: str, ip: str, tcp_port: int, status: str = DEFAULT_STATUS) -> bool:
        """Add or refresh a peer and emit online/status-change notices outside the lock."""
        clean_name = name.strip()
        key = clean_name.lower()
        if not key:
            raise ValueError("peer name must not be empty")

        now = self._time_fn()
        notice: Optional[str] = None

        with self._lock:
            peer = self._peers.get(key)
            if peer is None:
                self._peers[key] = Peer(clean_name, ip, int(tcp_port), status, now)
                notice = f"{clean_name} ({ip}) is now online" + (f" ({status})" if status != DEFAULT_STATUS else "")
                is_new = True
            else:
                old_status = peer.status
                peer.name, peer.ip, peer.tcp_port, peer.status, peer.last_seen = clean_name, ip, int(tcp_port), status, now
                is_new = False
                if old_status != status:
                    notice = f"{clean_name} is now {status}"

        if notice:
            self._notify(notice)
        return is_new

    def remove_expired(self) -> List[Peer]:
        """Remove peers silent for >= timeout and emit offline notices."""
        now = self._time_fn()
        with self._lock:
            expired_keys = [k for k, p in self._peers.items() if now - p.last_seen >= self._timeout]
            removed = [replace(self._peers.pop(k)) for k in expired_keys]

        for peer in removed:
            self._notify(f"{peer.name} ({peer.ip}) went offline")
        return removed

    def list_peers(self) -> List[Peer]:
        self.remove_expired()
        with self._lock:
            items = self._sorted_items()
            self._last_order = [k for k, _ in items]
            return [replace(p) for _, p in items]

    def get_peer(self, query: str) -> Optional[Peer]:
        """Resolve an online peer by name (case-insensitive) or 1-based /list number."""
        self.remove_expired()
        token = (query or "").strip()
        if not token:
            return None

        with self._lock:
            if token.isdigit():
                idx = int(token) - 1
                order = self._last_order or [k for k, _ in self._sorted_items()]
                if 0 <= idx < len(order):
                    peer = self._peers.get(order[idx])
                    return replace(peer) if peer is not None else None
                return None

            peer = self._peers.get(token.lower())
            return replace(peer) if peer is not None else None

    def format_list(self) -> str:
        peers = self.list_peers()
        if not peers:
            return ""
        name_w = max(len(p.name) for p in peers)
        ip_w = max(len(f"({p.ip})") for p in peers)
        return "\n".join(
            f"  {i}. {p.name:<{name_w}}  {f'({p.ip})':<{ip_w}}  {p.status}"
            for i, p in enumerate(peers, 1)
        )

    def __len__(self) -> int:
        with self._lock:
            return len(self._peers)
