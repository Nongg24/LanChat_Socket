"""Gửi và nhận file qua kết nối TCP riêng để không làm gián đoạn chat."""

import os
import socket
import threading

from src.config import CONNECT_TIMEOUT, DOWNLOADS_DIR, FILE_CHUNK_SIZE
from src.protocol import build_file, parse_file, recv_exact, recv_line


class FileTransferManager:
    def __init__(self, ui=None, stop_event=None, downloads_dir=DOWNLOADS_DIR, chunk_size=FILE_CHUNK_SIZE):
        self.ui = ui
        self.stop_event = stop_event or threading.Event()
        self.downloads_dir = str(downloads_dir)
        self.chunk_size = int(chunk_size)

    def send_file(self, peer, filepath, sender_name):
        """Mở luồng nền gửi file để người dùng vẫn chat bình thường."""
        if not os.path.isfile(filepath):
            if self.ui:
                self.ui.show_error(f"File not found: {filepath}")
            return None

        filename = os.path.basename(filepath)
        size = os.path.getsize(filepath)
        try:
            header = (build_file(sender_name, filename, size) + "\n").encode("utf-8")
        except ValueError as exc:
            if self.ui:
                self.ui.show_error(f"Invalid filename: {exc}")
            return None

        thread = threading.Thread(
            target=self._send_worker,
            args=(peer, filepath, filename, size, header),
            name=f"file-send-{filename}",
            daemon=True,
        )
        thread.start()
        return thread

    def _send_worker(self, peer, filepath, filename, size, header):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.settimeout(CONNECT_TIMEOUT)
            sock.connect((peer.ip, peer.tcp_port))
            sock.settimeout(None)
            sock.sendall(header)

            if size == 0:
                if self.ui:
                    self.ui.show_progress(filename, 100, done=True)
                return

            sent = 0
            next_pct = 10
            with open(filepath, "rb") as f:
                while sent < size:
                    if self.stop_event.is_set():
                        raise OSError("transfer cancelled")
                    chunk = f.read(self.chunk_size)
                    if not chunk:
                        break
                    sock.sendall(chunk)
                    sent += len(chunk)
                    pct = (sent * 100) // size
                    if sent == size and self.ui:
                        self.ui.show_progress(filename, 100, done=True)
                    elif pct >= next_pct and self.ui:
                        self.ui.show_progress(filename, pct, done=False)
                        while next_pct <= pct:
                            next_pct += 10
        except OSError as exc:
            if self.ui:
                self.ui.show_error(f"Cannot send '{filename}' to {peer.name}: {exc}")
        finally:
            try:
                sock.close()
            except OSError:
                pass

    def receive_file(self, sock, header=None):
        """Nhận file theo đúng kích thước và tự xóa file dở nếu đứt kết nối."""
        save_path = None
        filename = "unknown"
        try:
            if header is None:
                header = parse_file(recv_line(sock))
            sender = header["sender"]
            # Chỉ lấy tên file, chặn đường dẫn độc hại như ../../
            filename = os.path.basename(header["filename"].replace("\\", "/")).strip()
            if not filename or filename in (".", ".."):
                raise ValueError("invalid filename")
            size = header["size"]

            os.makedirs(self.downloads_dir, exist_ok=True)
            save_path = os.path.join(self.downloads_dir, filename)

            received = 0
            with open(save_path, "wb") as f:
                while received < size:
                    if self.stop_event.is_set():
                        raise EOFError("transfer cancelled")
                    chunk = recv_exact(sock, min(self.chunk_size, size - received))
                    f.write(chunk)
                    received += len(chunk)

            if self.ui:
                self.ui.show_system(f"Received '{filename}' ({size} bytes) from {sender} -> {save_path}")
            return save_path
        except (EOFError, OSError, ValueError) as exc:
            # File đã đóng sau khi thoát khối `with`, xóa an toàn cả trên Windows
            if save_path and os.path.exists(save_path):
                os.remove(save_path)
            if self.ui:
                self.ui.show_error(f"File transfer '{filename}' failed ({exc}). Partial file deleted.")
            return None
