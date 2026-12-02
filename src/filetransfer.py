"""Threaded TCP file transfer manager with progress reporting and partial-file cleanup."""

from __future__ import annotations

import posixpath
import socket
import threading
from pathlib import Path
from typing import Any, Optional, Tuple, Union

from src.config import (
    DOWNLOADS_DIR,
    FILE_CHUNK_SIZE,
    MAX_HEADER_LINE_BYTES,
    PROGRESS_STEP_PERCENT,
    TCP_CONNECT_TIMEOUT,
    TCP_IO_TIMEOUT,
)
from src.peers import Peer
from src.protocol import build_file, parse_file, recv_line


def format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    value = float(num_bytes)
    for unit in ("KB", "MB", "GB", "TB"):
        value /= 1024.0
        if value < 1024.0 or unit == "TB":
            return f"{value:.1f} {unit}"
    return f"{num_bytes} B"


def sanitize_filename(raw_name: str) -> str:
    """Keep only a safe basename inside downloads/."""
    if raw_name is None:
        raise ValueError("filename is required")
    base = posixpath.basename(str(raw_name).replace("\\", "/")).strip()
    if not base or base in (".", "..") or "|" in base or any(ord(c) < 32 for c in base):
        raise ValueError("invalid filename")
    return base


class FileTransferManager:
    """Sends files in background threads and saves incoming files into ``downloads/``."""

    def __init__(
        self,
        ui: Any = None,
        stop_event: Optional[threading.Event] = None,
        *,
        downloads_dir: Union[str, Path] = DOWNLOADS_DIR,
        chunk_size: int = FILE_CHUNK_SIZE,
        connect_timeout: float = TCP_CONNECT_TIMEOUT,
        io_timeout: float = TCP_IO_TIMEOUT,
        progress_step: int = PROGRESS_STEP_PERCENT,
    ) -> None:
        self.ui = ui
        self.stop_event = stop_event or threading.Event()
        self.downloads_dir = Path(downloads_dir)
        self.chunk_size = int(chunk_size)
        self.connect_timeout = float(connect_timeout)
        self.io_timeout = float(io_timeout)
        self.progress_step = int(progress_step)
        self._lock = threading.Lock()
        self._threads: set[threading.Thread] = set()

    def _ui_call(self, method: str, *args, **kwargs) -> None:
        fn = getattr(self.ui, method, None)
        if fn is not None:
            fn(*args, **kwargs)

    def _open_unique_file(self, filename: str) -> Tuple[Path, Any]:
        with self._lock:
            self.downloads_dir.mkdir(parents=True, exist_ok=True)
            stem, suffix = Path(filename).stem, Path(filename).suffix
            n = 0
            while True:
                candidate = self.downloads_dir / (filename if n == 0 else f"{stem} ({n}){suffix}")
                try:
                    return candidate, open(candidate, "xb")
                except FileExistsError:
                    n += 1

    def send_file(
        self,
        peer: Peer,
        filepath: Union[str, Path],
        sender_name: str,
        *,
        blocking: bool = False,
    ) -> Optional[threading.Thread]:
        """Send a file to ``peer`` over a dedicated TCP connection."""
        path = Path(filepath)
        if not path.exists():
            self._ui_call("show_error", f"File not found: {filepath}")
            return None
        if not path.is_file():
            self._ui_call("show_error", f"Not a regular file: {filepath}")
            return None

        try:
            size = path.stat().st_size
            filename = sanitize_filename(path.name)
            header = f"{build_file(sender_name, filename, size)}\n".encode("utf-8")
            with open(path, "rb"):
                pass
        except (OSError, ValueError) as exc:
            self._ui_call("show_error", f"Cannot send '{filepath}': {exc}")
            return None

        def _worker() -> None:
            sock: Optional[socket.socket] = None
            sent = 0
            label = f"{filename} ({format_size(size)})"
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(self.connect_timeout)
                sock.connect((peer.ip, peer.tcp_port))
                sock.settimeout(self.io_timeout)
                sock.sendall(header)

                if size == 0:
                    self._ui_call("show_progress", label, 100, done=True)
                    return

                next_step = self.progress_step
                with open(path, "rb") as fh:
                    while sent < size:
                        if self.stop_event.is_set():
                            raise InterruptedError("transfer cancelled")
                        chunk = fh.read(self.chunk_size)
                        if not chunk:
                            break
                        sock.sendall(chunk)
                        sent += len(chunk)
                        pct = (sent * 100) // size
                        if sent == size:
                            self._ui_call("show_progress", label, 100, done=True)
                        elif pct >= next_step:
                            self._ui_call("show_progress", label, pct, done=False)
                            while next_step <= pct and next_step < 100:
                                next_step += self.progress_step
            except InterruptedError:
                self._ui_call("show_error", f"File transfer '{filename}' cancelled.")
            except (ConnectionRefusedError, TimeoutError, socket.timeout) as exc:
                self._ui_call("show_error", f"Could not send '{filename}' to {peer.name}: peer unavailable ({exc})")
            except OSError as exc:
                self._ui_call("show_error", f"File transfer '{filename}' interrupted after {sent}/{size} bytes: {exc}")
            finally:
                if sock is not None:
                    try:
                        sock.close()
                    except OSError:
                        pass
                with self._lock:
                    self._threads.discard(threading.current_thread())

        if blocking:
            _worker()
            return None

        thread = threading.Thread(target=_worker, name=f"file-send-{filename}", daemon=True)
        with self._lock:
            self._threads.add(thread)
        thread.start()
        return thread

    def receive_file(self, sock: Any, header: Optional[dict[str, Any]] = None) -> Optional[Path]:
        """Receive a ``FILE`` stream into ``downloads/`` and delete partial data on failure."""
        try:
            if header is None:
                header = parse_file(recv_line(sock, MAX_HEADER_LINE_BYTES))
            sender = str(header["sender"])
            safe_name = sanitize_filename(header["filename"])
            expected_size = int(header["size"])
        except (EOFError, ValueError, KeyError, UnicodeDecodeError) as exc:
            self._ui_call("show_error", f"Invalid incoming FILE header: {exc}")
            return None

        saved_path, fh = self._open_unique_file(safe_name)
        completed = False
        received = 0
        try:
            if hasattr(sock, "settimeout"):
                sock.settimeout(self.io_timeout)
            while received < expected_size:
                if self.stop_event.is_set():
                    raise InterruptedError("transfer cancelled")
                chunk = sock.recv(min(self.chunk_size, expected_size - received))
                if not chunk:
                    raise EOFError(f"peer disconnected after {received} of {expected_size} bytes")
                fh.write(chunk)
                received += len(chunk)

            fh.close()
            fh = None
            if saved_path.stat().st_size != expected_size:
                raise IOError("received file size mismatch")

            completed = True
            self._ui_call("show_system", f"Received '{saved_path.name}' ({format_size(expected_size)}) from {sender} -> {saved_path}")
            return saved_path
        except (EOFError, InterruptedError, socket.timeout, OSError, ValueError) as exc:
            if fh is not None:
                fh.close()
                fh = None
            saved_path.unlink(missing_ok=True)
            self._ui_call("show_error", f"File transfer '{safe_name}' from {sender} failed ({exc}). Partial file deleted.")
            return None
        finally:
            if fh is not None:
                fh.close()
            if not completed:
                saved_path.unlink(missing_ok=True)

    def shutdown(self) -> None:
        with self._lock:
            threads = list(self._threads)
        for t in threads:
            t.join(timeout=1.0)
