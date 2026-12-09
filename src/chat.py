"""Quản lý chat TCP nhiều người dùng, lưu lịch sử và đếm tin chưa đọc."""

import socket
import threading

from src.config import CONNECT_TIMEOUT
from src.filetransfer import FileTransferManager
from src.protocol import BYE, FILE, MSG, build_bye, build_msg, parse_message, recv_line


def _close_sock(sock):
    """Đóng socket an toàn và đánh thức luồng đang chặn ở recv()."""
    if sock is None:
        return
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


class ChatManager:
    def __init__(self, name, tcp_port, discovery, ui, stop_event=None, file_transfer=None):
        self.name = name.strip()
        self.tcp_port = int(tcp_port)
        self.discovery = discovery
        self.ui = ui
        self.stop_event = stop_event or threading.Event()
        self.file_transfer = file_transfer or FileTransferManager(ui=ui, stop_event=self.stop_event)

        self.lock = threading.Lock()
        self.current_peer = None  # Peer đang mở chat hiện tại
        self.conns = {}           # key (tên viết thường) -> socket TCP đang mở
        self.histories = {}       # key -> danh sách (người gửi, nội dung)
        self.unread = {}          # key -> số tin nhắn chưa đọc
        self.all_sockets = set()  # Tất cả socket để dọn sạch khi tắt app

        self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_sock.settimeout(1.0)
            self.server_sock.bind(("", self.tcp_port))
            self.server_sock.listen(16)
        except OSError:
            _close_sock(self.server_sock)
            raise

    @property
    def bound_port(self):
        return int(self.server_sock.getsockname()[1])

    def _remove_conn(self, sock):
        was_active = False
        with self.lock:
            self.all_sockets.discard(sock)
            for key, tracked in list(self.conns.items()):
                if tracked is sock:
                    self.conns.pop(key)
                    was_active = True
                    if self.current_peer and self.current_peer.name.lower() == key:
                        self.current_peer = None
                    break
        _close_sock(sock)
        return was_active

    def accept_loop(self):
        """Luồng nền: chờ kết nối TCP tới và tạo 1 luồng nhận cho mỗi kết nối."""
        while not self.stop_event.is_set():
            try:
                conn, addr = self.server_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            with self.lock:
                self.all_sockets.add(conn)
            threading.Thread(
                target=self._recv_loop,
                args=(conn, addr[0]),
                name=f"tcp-recv-{addr[0]}:{addr[1]}",
                daemon=True,
            ).start()

    def _recv_loop(self, conn, peer_name):
        """Đọc các gói MSG / FILE / BYE từ một kết nối TCP."""
        try:
            while not self.stop_event.is_set():
                try:
                    line = recv_line(conn)
                except (EOFError, OSError, ValueError):
                    if not self.stop_event.is_set() and self._remove_conn(conn):
                        self.ui.show_system(f"{peer_name} disconnected.")
                    break

                try:
                    msg = parse_message(line)
                except (ValueError, UnicodeDecodeError) as exc:
                    self.ui.show_error(f"Invalid TCP message from {peer_name}: {exc}")
                    continue

                if msg["type"] == FILE:
                    self.file_transfer.receive_file(conn, header=msg)
                    break

                if msg["type"] == MSG:
                    sender = msg["sender"]
                    text = msg["text"]
                    peer_name = sender
                    key = sender.lower()

                    with self.lock:
                        self.conns.setdefault(key, conn)
                        self.histories.setdefault(key, []).append((sender, text))
                        is_active = self.current_peer is None or self.current_peer.name.lower() == key
                        if not is_active:
                            self.unread[key] = self.unread.get(key, 0) + 1
                            unread_count = self.unread[key]

                    if is_active:
                        self.ui.show_chat(sender, text)
                    else:
                        self.ui.show_system(
                            f"New message from {sender} ({unread_count} unread). Type /chat {sender} to view."
                        )

                elif msg["type"] == BYE:
                    self._remove_conn(conn)
                    self.ui.show_system(f"{msg['username']} left the chat.")
                    break
        finally:
            self._remove_conn(conn)

    def open_chat(self, target):
        """Mở chat hoặc chuyển sang cửa sổ chat với một peer đang online."""
        peer = self.discovery.get_peer(target)
        if peer is None:
            self.ui.show_error(f"User '{target}' is not online. Type /list to see online users.")
            return

        key = peer.name.lower()
        with self.lock:
            need_connect = key not in self.conns

        # Chỉ mở TCP mới nếu chưa có kết nối sẵn với peer này
        if need_connect:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                sock.settimeout(CONNECT_TIMEOUT)
                sock.connect((peer.ip, peer.tcp_port))
                sock.settimeout(None)
            except OSError as exc:
                _close_sock(sock)
                self.ui.show_error(f"Could not connect to {peer.name} ({peer.ip}:{peer.tcp_port}): {exc}")
                return

            with self.lock:
                self.conns[key] = sock
                self.all_sockets.add(sock)
            threading.Thread(
                target=self._recv_loop,
                args=(sock, peer.name),
                name=f"tcp-chat-{peer.name}",
                daemon=True,
            ).start()

        with self.lock:
            self.current_peer = peer
            history = list(self.histories.get(key, []))
            self.unread[key] = 0

        self.ui.show_system(f"Chatting with {peer.name} ({peer.ip}:{peer.tcp_port})")
        if history:
            self.ui.show_system(f"--- Chat history with {peer.name} ---")
            for sender, text in history:
                self.ui.show_chat(sender, text)

    def send_message(self, text):
        with self.lock:
            peer = self.current_peer
            sock = self.conns.get(peer.name.lower()) if peer else None
        if peer is None or sock is None:
            self.ui.show_error("No active chat. Use /chat <name|number> first.")
            return

        try:
            payload = (build_msg(self.name, text) + "\n").encode("utf-8")
        except ValueError as exc:
            self.ui.show_error(f"Invalid message: {exc}")
            return

        try:
            sock.sendall(payload)
        except OSError as exc:
            self.ui.show_error(f"Failed to send message to {peer.name}: {exc}")
            self._remove_conn(sock)
            return

        with self.lock:
            self.histories.setdefault(peer.name.lower(), []).append((self.name, text))
        self.ui.show_chat(self.name, text)

    def send_file(self, filepath):
        with self.lock:
            peer = self.current_peer
        if peer is None:
            self.ui.show_error("No active chat. Use /chat <name|number> before /send.")
            return
        self.file_transfer.send_file(peer, filepath, self.name)

    def leave_chat(self):
        with self.lock:
            peer = self.current_peer
            sock = self.conns.pop(peer.name.lower(), None) if peer else None
            self.current_peer = None
            if sock:
                self.all_sockets.discard(sock)

        if peer is None:
            self.ui.show_system("Not currently in a chat.")
            return

        if sock:
            try:
                sock.sendall((build_bye(self.name) + "\n").encode("utf-8"))
            except OSError:
                pass
            _close_sock(sock)
        self.ui.show_system(f"Left chat with {peer.name}.")

    def shutdown(self):
        self.stop_event.set()
        with self.lock:
            self.current_peer = None
            conns = list(self.conns.values())
            self.conns.clear()
            sockets = list(self.all_sockets)
            self.all_sockets.clear()

        for sock in conns:
            try:
                sock.sendall((build_bye(self.name) + "\n").encode("utf-8"))
            except OSError:
                pass
        for sock in sockets:
            _close_sock(sock)
        _close_sock(self.server_sock)
