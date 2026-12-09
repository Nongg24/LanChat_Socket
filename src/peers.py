"""Danh sách người dùng đang online, có khóa Lock và tự xóa khi quá hạn."""

import threading
import time

from src.config import PEER_TIMEOUT


class Peer:
    def __init__(self, name, ip, tcp_port, status="online", last_seen=None):
        self.name = name
        self.ip = ip
        self.tcp_port = int(tcp_port)
        self.status = status
        self.last_seen = time.monotonic() if last_seen is None else last_seen


class PeerTable:
    def __init__(self, ui=None, timeout=PEER_TIMEOUT):
        self.ui = ui
        self.timeout = float(timeout)
        self.lock = threading.Lock()
        self.peers = {}       # key: tên viết thường -> đối tượng Peer
        self.last_order = []  # Lưu thứ tự từ lệnh /list gần nhất để /chat <số> khớp

    def update(self, name, ip, tcp_port, status="online"):
        """Thêm mới hoặc cập nhật peer khi nhận được gói HELLO."""
        clean_name = name.strip()
        key = clean_name.lower()
        now = time.monotonic()
        notice = None

        with self.lock:
            peer = self.peers.get(key)
            if peer is None:
                self.peers[key] = Peer(clean_name, ip, tcp_port, status, now)
                notice = f"{clean_name} ({ip}) is now online"
            else:
                if peer.status != status:
                    notice = f"{clean_name} is now {status}"
                peer.name = clean_name
                peer.ip = ip
                peer.tcp_port = int(tcp_port)
                peer.status = status
                peer.last_seen = now

        # In thông báo ngoài lock để tránh deadlock với ui.lock
        if notice and self.ui:
            self.ui.show_system(notice)

    def remove_expired(self):
        """Xóa các peer im lặng quá `timeout` giây (mặc định 10s)."""
        now = time.monotonic()
        with self.lock:
            expired = [k for k, p in self.peers.items() if now - p.last_seen >= self.timeout]
            removed = [self.peers.pop(k) for k in expired]

        for peer in removed:
            if self.ui:
                self.ui.show_system(f"{peer.name} ({peer.ip}) went offline")
        return removed

    def list_peers(self):
        self.remove_expired()
        with self.lock:
            items = sorted(self.peers.values(), key=lambda p: p.name.lower())
            self.last_order = [p.name.lower() for p in items]
            return items

    def get_peer(self, query):
        """Tìm peer theo tên hoặc theo số thứ tự từ /list."""
        self.remove_expired()
        token = (query or "").strip()
        if not token:
            return None

        with self.lock:
            if token.isdigit():
                idx = int(token) - 1
                order = self.last_order or sorted(self.peers.keys())
                if 0 <= idx < len(order):
                    return self.peers.get(order[idx])
                return None
            return self.peers.get(token.lower())

    def format_list(self):
        peers = self.list_peers()
        if not peers:
            return ""
        return "\n".join(
            f"  {i}. {p.name:<12} ({p.ip})  {p.status}"
            for i, p in enumerate(peers, 1)
        )
