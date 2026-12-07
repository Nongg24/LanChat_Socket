# Report Section 2 — File Transfer (TCP)

**Owner:** Nguyễn Văn Hoàng Long (Student ID: 25120095)

## 2.1 Protocol Choice & Non-Blocking Concurrency

LanChat transfers files over **TCP (`SOCK_STREAM`)** rather than UDP because file payloads require reliable, in-order, corruption-free byte delivery and built-in flow/congestion control.

Crucially, file transfers must **never block interactive chatting**:
- Outgoing `/send <file>` launches a dedicated daemon thread (`file-send-<filename>`) in `FileTransferManager.send_file()` (`src/filetransfer.py`) and opens an **independent TCP connection** to the recipient's `tcp_port`.
- Incoming `FILE` connections are accepted by `ChatManager.accept_loop()` on their own `tcp-recv-*` thread and handed directly to `FileTransferManager.receive_file()`. Because chat messages travel over separate sockets, both peers can send and receive text messages at full responsiveness even during multi-megabyte transfers.

## 2.2 Framing & Stream Boundary Handling

TCP is an unframed byte stream, so a sender could coalesce the `FILE` header and the first bytes of file content into a single TCP segment. If the receiver used `sock.recv(4096)` to read the header, binary payload bytes could be consumed and lost from the file stream.

To prevent this:
1. The sender transmits a newline-terminated header followed immediately by exact raw file bytes:
   ```text
   FILE|<sender>|<filename>|<size_in_bytes>\n<raw file bytes>
   ```
2. On the receiving side, `protocol.recv_line(sock, max_bytes=4096)` reads **one byte at a time** until `\n`, leaving every byte of the file payload intact in the OS socket receive buffer.
3. `FileTransferManager.receive_file()` then loops on `sock.recv(min(65536, expected_size - received))` until either `expected_size` bytes are written or `recv()` returns `b""` (unexpected EOF).

## 2.3 Progress Reporting & Safe Disk Storage

- **Progress Indicator**: `send_file()` tracks cumulative bytes sent (`sent`) and emits `ui.show_progress("<filename> (<human_size>)", percent, done=...)` at configurable percentage steps (`PROGRESS_STEP_PERCENT = 10%`) and unconditionally at `100%` (`done=True`), including for 0-byte empty files.
- **Path Traversal Sanitization**: `sanitize_filename()` normalizes `\` to `/`, extracts only the final path component (`posixpath.basename`), and rejects `.`, `..`, `|`, and control characters so a malicious header like `../../evil.exe` cannot write outside `downloads/`.
- **Atomic Collision Handling**: `_open_unique_file()` opens the target path under `self._lock` with exclusive-create mode (`"xb"`), automatically incrementing `name (1).ext`, `name (2).ext`, ... when a file with the same name already exists.
- **Size Verification**: After flushing and closing the file handle, `receive_file()` checks `saved_path.stat().st_size == expected_size` before announcing completion.

## 2.4 Error Handling & Partial File Cleanup

| Failure Scenario | Handling in `FileTransferManager` |
| --- | --- |
| Missing file or directory passed to `/send` | Validated synchronously before spawning a thread; displays `[!] File not found` or `[!] Not a regular file`. |
| Recipient offline / unreachable | `connect()` timeout or `ConnectionRefusedError` is caught in the sender thread and reported via `ui.show_error()`. |
| Peer disconnects mid-transfer | `recv()` returns `b""` before `expected_size`; receiver closes the file handle (required on Windows before unlinking), deletes the partial file (`unlink(missing_ok=True)`), and prints an error notice. |
| Transfer cancelled or app shuts down | `stop_event` aborts both sender and receiver loops cleanly; receiver deletes the incomplete file. |
