"""TCP chat manager (owned by Việt Long) integrated with Văn Hoàng Long's FileTransferManager."""

from __future__ import annotations

import socket
import threading
from typing import Any, Optional

from src.config import MAX_HEADER_LINE_BYTES, TCP_ACCEPT_TIMEOUT, TCP_CONNECT_TIMEOUT
from src.filetransfer import FileTransferManager
from src.peers import Peer
from src.protocol import BYE, FILE, MSG, build_bye, build_msg, parse_message, recv_line


class ChatManager:
    """Manages TCP connections for multi-peer chat and delegates file transfers."""

    def __init__(
        self,
        name: str,
        tcp_port: int,
        discovery: Any,
        ui: Any,
        stop_event: Optional[threading.Event] = None,
        file_transfer: Optional[FileTransferManager] = None,
    ) -> None:
        self.name = name.strip()
        self.tcp_port = int(tcp_port)
        self.discovery = discovery
        self.ui = ui
        self.stop_event = stop_event or threading.Event()
        self.file_transfer = file_transfer or FileTransferManager(ui=ui, stop_event=self.stop_event)

        self._lock = threading.Lock()
        self._current_peer: Optional[Peer] = None
        self._conns: dict[str, socket.socket] = {}
        self._histories: dict[str, list[tuple[str, str]]] = {}
        self._unread: dict[str, int] = {}
        self._sockets: set[socket.socket] = set()
        self._closed = False

        self._server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self._server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._server_sock.settimeout(TCP_ACCEPT_TIMEOUT)
            self._server_sock.bind(("", self.tcp_port))
            self._server_sock.listen(16)
        except OSError:
            self._close(self._server_sock)
            raise

    @property
    def bound_port(self) -> int:
        return int(self._server_sock.getsockname()[1])

    def get_current_peer(self) -> Optional[Peer]:
        with self._lock:
            return self._current_peer

    def get_history(self, peer_name: str) -> list[tuple[str, str]]:
        with self._lock:
            return list(self._histories.get(peer_name.strip().lower(), []))

    def get_unread_count(self, peer_name: str) -> int:
        with self._lock:
            return self._unread.get(peer_name.strip().lower(), 0)

    @staticmethod
    def _close(sock: Optional[socket.socket]) -> None:
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass

    def _drop_socket(self, sock: socket.socket, peer_key: Optional[str] = None) -> bool:
        was_tracked = False
        with self._lock:
            self._sockets.discard(sock)
            if peer_key and self._conns.get(peer_key) is sock:
                self._conns.pop(peer_key, None)
                was_tracked = True
                if self._current_peer is not None and self._current_peer.name.lower() == peer_key:
                    self._current_peer = None
            else:
                for key, tracked in list(self._conns.items()):
                    if tracked is sock:
                        self._conns.pop(key, None)
                        was_tracked = True
                        if self._current_peer is not None and self._current_peer.name.lower() == key:
                            self._current_peer = None
                        break
        self._close(sock)
        return was_tracked

    def accept_loop(self) -> None:
        while not self.stop_event.is_set() and not self._closed:
            try:
                conn, addr = self._server_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                if self.stop_event.is_set() or self._closed:
                    break
                continue

            with self._lock:
                self._sockets.add(conn)
            threading.Thread(
                target=self._recv_loop,
                args=(conn, addr[0]),
                name=f"tcp-recv-{addr[0]}:{addr[1]}",
                daemon=True,
            ).start()

    def _recv_loop(
        self,
        conn: socket.socket,
        peer_label: str,
        peer_key: Optional[str] = None,
        outgoing: bool = False,
    ) -> None:
        """Read MSG/FILE/BYE frames from a TCP peer socket until BYE or disconnect."""
        try:
            while not self.stop_event.is_set() and not self._closed:
                try:
                    line = recv_line(conn, MAX_HEADER_LINE_BYTES)
                except EOFError:
                    if not self.stop_event.is_set() and not self._closed:
                        if self._drop_socket(conn, peer_key):
                            self.ui.show_system(f"{peer_label} disconnected.")
                    break
                except socket.timeout:
                    if not self.stop_event.is_set() and not self._closed:
                        self.ui.show_error(f"Connection to {peer_label} timed out.")
                    break
                except ValueError as exc:
                    if not self.stop_event.is_set() and not self._closed:
                        self.ui.show_error(f"Invalid TCP framing from {peer_label}: {exc}")
                    break
                except OSError:
                    if not self.stop_event.is_set() and not self._closed:
                        if self._drop_socket(conn, peer_key):
                            self.ui.show_system(f"{peer_label} disconnected.")
                    break

                try:
                    msg = parse_message(line)
                except (ValueError, UnicodeDecodeError) as exc:
                    self.ui.show_error(f"Invalid TCP message from {peer_label}: {exc}")
                    continue

                if msg["type"] == FILE:
                    self.file_transfer.receive_file(conn, header=msg)
                    if not outgoing:
                        break
                elif msg["type"] == MSG:
                    sender = msg["sender"]
                    text = msg["text"]
                    peer_label = sender
                    peer_key = sender.lower()

                    with self._lock:
                        self._conns.setdefault(peer_key, conn)
                        self._histories.setdefault(peer_key, []).append((sender, text))
                        current_key = self._current_peer.name.lower() if self._current_peer is not None else None
                        if current_key is None or current_key == peer_key:
                            show_directly = True
                            unread = 0
                        else:
                            show_directly = False
                            unread = self._unread.get(peer_key, 0) + 1
                            self._unread[peer_key] = unread

                    if show_directly:
                        self.ui.show_chat(sender, text)
                    else:
                        self.ui.show_system(
                            f"New message from {sender} ({unread} unread). Type /chat {sender} to view."
                        )
                elif msg["type"] == BYE:
                    username = msg["username"]
                    peer_key = username.lower()
                    self._drop_socket(conn, peer_key)
                    self.ui.show_system(f"{username} left the chat.")
                    break
        finally:
            self._drop_socket(conn, peer_key)

    def open_chat(self, target: str) -> None:
        peer = self.discovery.get_peer(target)
        if peer is None:
            self.ui.show_error(f"User '{target}' is not online. Type /list to see online users.")
            return

        peer_key = peer.name.lower()
        with self._lock:
            if (
                self._current_peer is not None
                and self._current_peer.name.lower() == peer_key
                and peer_key in self._conns
            ):
                already_open = True
                need_connect = False
            else:
                already_open = False
                need_connect = peer_key not in self._conns

        if already_open:
            self.ui.show_system(f"Already chatting with {peer.name}.")
            return

        if need_connect:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                sock.settimeout(TCP_CONNECT_TIMEOUT)
                sock.connect((peer.ip, peer.tcp_port))
                sock.settimeout(None)
            except socket.timeout:
                self._close(sock)
                self.ui.show_error(f"Connection to {peer.name} ({peer.ip}:{peer.tcp_port}) timed out.")
                return
            except OSError as exc:
                self._close(sock)
                self.ui.show_error(f"Could not connect to {peer.name} ({peer.ip}:{peer.tcp_port}): {exc}")
                return

            closed = False
            started_new = False
            with self._lock:
                if self._closed or self.stop_event.is_set():
                    closed = True
                elif peer_key not in self._conns:
                    self._conns[peer_key] = sock
                    self._sockets.add(sock)
                    started_new = True

            if closed or not started_new:
                self._close(sock)
                if closed:
                    return
            else:
                threading.Thread(
                    target=self._recv_loop,
                    args=(sock, peer.name, peer_key, True),
                    name=f"tcp-chat-{peer.name}",
                    daemon=True,
                ).start()

        with self._lock:
            self._current_peer = peer
            history = list(self._histories.get(peer_key, []))
            self._unread[peer_key] = 0

        if need_connect:
            self.ui.show_system(f"Connected to {peer.name} ({peer.ip}:{peer.tcp_port})")
        else:
            self.ui.show_system(f"Switched to chat with {peer.name} ({peer.ip}:{peer.tcp_port})")

        if history:
            self.ui.show_system(f"--- Chat history with {peer.name} ---")
            for sender, text in history:
                self.ui.show_chat(sender, text)

    def send_message(self, text: str) -> None:
        with self._lock:
            peer = self._current_peer
            sock = self._conns.get(peer.name.lower()) if peer is not None else None
        if peer is None or sock is None:
            self.ui.show_error("No active chat. Use /chat <name|number> first.")
            return

        try:
            payload = f"{build_msg(self.name, text)}\n".encode("utf-8")
        except ValueError as exc:
            self.ui.show_error(f"Invalid message: {exc}")
            return

        try:
            sock.sendall(payload)
        except OSError as exc:
            self.ui.show_error(f"Failed to send message to {peer.name}: {exc}")
            self._drop_socket(sock, peer.name.lower())
            return

        with self._lock:
            self._histories.setdefault(peer.name.lower(), []).append((self.name, text))
        self.ui.show_chat(self.name, text)

    def send_file(self, filepath: str) -> None:
        with self._lock:
            peer = self._current_peer
        if peer is None:
            self.ui.show_error("No active chat. Use /chat <name|number> before /send.")
            return
        self.file_transfer.send_file(peer, filepath, self.name)

    def leave_chat(self) -> None:
        with self._lock:
            peer = self._current_peer
            if peer is None:
                sock = None
            else:
                sock = self._conns.pop(peer.name.lower(), None)
                self._current_peer = None
                if sock is not None:
                    self._sockets.discard(sock)

        if peer is None:
            self.ui.show_system("Not currently in a chat.")
            return

        if sock is not None:
            try:
                sock.sendall(f"{build_bye(self.name)}\n".encode("utf-8"))
            except OSError:
                pass
            self._close(sock)
        self.ui.show_system(f"Left chat with {peer.name}.")

    def shutdown(self) -> None:
        with self._lock:
            self._closed = True
            self._current_peer = None
            conns = list(self._conns.values())
            self._conns.clear()
            sockets = list(self._sockets)
            self._sockets.clear()

        for sock in conns:
            try:
                sock.sendall(f"{build_bye(self.name)}\n".encode("utf-8"))
            except OSError:
                pass
        for sock in sockets:
            self._close(sock)
        self._close(self._server_sock)
        self.file_transfer.shutdown()
