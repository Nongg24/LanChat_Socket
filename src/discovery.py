"""Tìm kiếm người dùng và cập nhật trạng thái qua UDP Broadcast."""

import socket
import threading

from src.config import (
    BROADCAST_INTERVAL,
    DEFAULT_BROADCAST_ADDR,
    DEFAULT_UDP_PORT,
    PEER_TIMEOUT,
    UDP_BUFFER_SIZE,
)
from src.peers import PeerTable
from src.protocol import build_hello, parse_hello


class DiscoveryManager:
    def __init__(
        self,
        name,
        tcp_port,
        bcast_addr=DEFAULT_BROADCAST_ADDR,
        ui=None,
        stop_event=None,
        udp_port=DEFAULT_UDP_PORT,
        broadcast_interval=BROADCAST_INTERVAL,
        peer_timeout=PEER_TIMEOUT,
    ):
        self.name = name.strip()
        self.tcp_port = int(tcp_port)
        self.bcast_addr = bcast_addr.strip()
        self.ui = ui
        self.stop_event = stop_event or threading.Event()
        self.udp_port = int(udp_port)
        self.broadcast_interval = float(broadcast_interval)

        self.status = "online"
        self.lock = threading.Lock()
        self.peers = PeerTable(ui=ui, timeout=peer_timeout)

        # Socket nhận UDP: bật SO_REUSEADDR để chạy nhiều cửa sổ trên cùng 1 máy
        self.listen_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.listen_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                try:
                    self.listen_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except OSError:
                    pass
            self.listen_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            self.listen_sock.settimeout(1.0)
            self.listen_sock.bind(("", self.udp_port))
        except OSError:
            self.listen_sock.close()
            raise

        # Socket gửi UDP Broadcast
        self.send_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.send_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

    def set_status(self, status):
        normalized = status.strip().lower()
        if normalized not in ("online", "away"):
            if self.ui:
                self.ui.show_error("Usage: /status <online|away>")
            return
        with self.lock:
            self.status = normalized
        if self.ui:
            self.ui.show_system(f"Status set to {normalized}")
        self.send_presence()

    def send_presence(self):
        with self.lock:
            payload = build_hello(self.name, self.tcp_port, self.status).encode("utf-8")
            try:
                self.send_sock.sendto(payload, (self.bcast_addr, self.udp_port))
                return True
            except OSError as exc:
                if not self.stop_event.is_set() and self.ui:
                    self.ui.show_error(f"UDP broadcast failed: {exc}")
                return False

    def broadcast_loop(self):
        """Luồng nền: định kỳ mỗi 3s gửi gói HELLO."""
        while not self.stop_event.is_set():
            self.send_presence()
            self.stop_event.wait(self.broadcast_interval)

    def _handle_packet(self, data, sender_ip):
        try:
            parsed = parse_hello(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return False  # Bỏ qua gói tin lỗi hoặc sai định dạng

        # Bỏ qua gói tin do chính mình phát ra
        if parsed["username"] == self.name and parsed["tcp_port"] == self.tcp_port:
            return False

        self.peers.update(parsed["username"], sender_ip, parsed["tcp_port"], parsed["status"])
        return True

    def listen_loop(self):
        """Luồng nền: lắng nghe gói HELLO và kiểm tra peer hết hạn."""
        while not self.stop_event.is_set():
            self.peers.remove_expired()
            try:
                data, addr = self.listen_sock.recvfrom(UDP_BUFFER_SIZE)
            except (socket.timeout, ConnectionResetError):
                continue
            except OSError:
                break
            self._handle_packet(data, addr[0])

    def show_online_users(self):
        text = self.peers.format_list()
        if self.ui:
            if text:
                self.ui.show_message(text)
            else:
                self.ui.show_system("No other users online.")

    def get_peer(self, query):
        return self.peers.get_peer(query)

    def get_online_peers(self):
        return self.peers.list_peers()

    def shutdown(self):
        for sock in (self.send_sock, self.listen_sock):
            try:
                sock.close()
            except OSError:
                pass
