"""Minimal runnable TCP chat scaffold (owned by VL) integrated with VHL's FileTransferManager.

NOTE FOR VL:
Sections marked ``TODO (VL)`` mark VL's remaining chat features (per-peer chat
history, unread message counters/notifications, and multi-peer switching).
"""

from __future__ import annotations

import socket
import threading
from typing import Any, Optional

from src.config import MAX_HEADER_LINE_BYTES, TCP_ACCEPT_TIMEOUT, TCP_CONNECT_TIMEOUT
from src.filetransfer import FileTransferManager
from src.peers import Peer
from src.protocol import BYE, FILE, MSG, build_bye, build_msg, parse_message, recv_line


class ChatManager:
    """Manages TCP connections for chat messages and delegates file transfers."""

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
        self._current_sock: Optional[socket.socket] = None
        self._sockets: set[socket.socket] = set()
        self._closed = False
        # TODO (VL): Add self._histories and self._unread_counts per peer.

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

    @staticmethod
    def _close(sock: Optional[socket.socket]) -> None:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    def _drop_socket(self, sock: socket.socket) -> bool:
        with self._lock:
            self._sockets.discard(sock)
            was_current = self._current_sock is sock
            if was_current:
                self._current_sock = None
                self._current_peer = None
        self._close(sock)
        return was_current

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

    def _recv_loop(self, conn: socket.socket, peer_label: str, outgoing: bool = False) -> None:
        """Read MSG/FILE/BYE frames from a TCP peer socket until BYE or disconnect."""
        try:
            while not self.stop_event.is_set() and not self._closed:
                try:
                    line = recv_line(conn, MAX_HEADER_LINE_BYTES)
                except EOFError:
                    if not self.stop_event.is_set() and not self._closed:
                        if not outgoing or self._current_sock is conn:
                            self.ui.show_system(f"{peer_label} disconnected.")
                    break
                except OSError:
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
                    peer_label = msg["sender"]
                    # TODO (VL): Store history & show unread notice if peer_label != current chat partner.
                    self.ui.show_chat(peer_label, msg["text"])
                elif msg["type"] == BYE:
                    self.ui.show_system(f"{msg['username']} left the chat.")
                    break
        finally:
            self._drop_socket(conn)

    def open_chat(self, target: str) -> None:
        peer = self.discovery.get_peer(target)
        if peer is None:
            self.ui.show_error(f"User '{target}' is not online. Type /list to see online users.")
            return

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.settimeout(TCP_CONNECT_TIMEOUT)
            sock.connect((peer.ip, peer.tcp_port))
            sock.settimeout(None)
        except OSError as exc:
            self._close(sock)
            self.ui.show_error(f"Could not connect to {peer.name} ({peer.ip}:{peer.tcp_port}): {exc}")
            return

        with self._lock:
            old_sock, old_peer = self._current_sock, self._current_peer
            self._current_peer, self._current_sock = peer, sock
            self._sockets.add(sock)

        if old_sock is not None:
            try:
                old_sock.sendall(f"{build_bye(self.name)}\n".encode("utf-8"))
            except OSError:
                pass
            self._drop_socket(old_sock)
            if old_peer is not None:
                self.ui.show_system(f"Closed previous chat with {old_peer.name}.")

        threading.Thread(
            target=self._recv_loop,
            args=(sock, peer.name, True),
            name=f"tcp-chat-{peer.name}",
            daemon=True,
        ).start()
        # TODO (VL): Replay stored chat history and clear unread counter for ``peer``.
        self.ui.show_system(f"Connected to {peer.name} ({peer.ip}:{peer.tcp_port})")

    def send_message(self, text: str) -> None:
        with self._lock:
            peer, sock = self._current_peer, self._current_sock
        if peer is None or sock is None:
            self.ui.show_error("No active chat. Use /chat <name|number> first.")
            return

        try:
            sock.sendall(f"{build_msg(self.name, text)}\n".encode("utf-8"))
            self.ui.show_chat(self.name, text)
        except (OSError, ValueError) as exc:
            self.ui.show_error(f"Failed to send message to {peer.name}: {exc}")
            self._drop_socket(sock)

    def send_file(self, filepath: str) -> None:
        with self._lock:
            peer = self._current_peer
        if peer is None:
            self.ui.show_error("No active chat. Use /chat <name|number> before /send.")
            return
        self.file_transfer.send_file(peer, filepath, self.name)

    def leave_chat(self) -> None:
        with self._lock:
            peer, sock = self._current_peer, self._current_sock
            self._current_peer = None
            self._current_sock = None
        if peer is None or sock is None:
            self.ui.show_system("Not currently in a chat.")
            return
        try:
            sock.sendall(f"{build_bye(self.name)}\n".encode("utf-8"))
        except OSError:
            pass
        self._drop_socket(sock)
        self.ui.show_system(f"Left chat with {peer.name}.")

    def shutdown(self) -> None:
        with self._lock:
            self._closed = True
            current_sock = self._current_sock
            self._current_sock = None
            self._current_peer = None
            sockets = list(self._sockets)
            self._sockets.clear()

        if current_sock is not None:
            try:
                current_sock.sendall(f"{build_bye(self.name)}\n".encode("utf-8"))
            except OSError:
                pass
        for s in sockets:
            self._close(s)
        self._close(self._server_sock)
        self.file_transfer.shutdown()
