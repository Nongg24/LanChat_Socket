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
3. `FileTransferManager.receive_file()` then loops on `protocol.recv_exact(sock, min(65536, size - received))` until all `size` bytes are written (or raises `EOFError` on unexpected disconnect).

## 2.3 Progress Reporting & Safe Disk Storage

- **Progress Indicator**: `_send_worker()` tracks cumulative bytes sent (`sent`) and emits `ui.show_progress(filename, percent, done=...)` every `10%` and unconditionally at `100%` (`done=True`), including for 0-byte empty files.
- **Path Traversal Sanitization**: `receive_file()` normalizes `\` to `/`, extracts only the final filename via `os.path.basename(...)`, and rejects empty, `.`, or `..` names so a malicious header like `../../evil.exe` cannot write outside `downloads/`.

## 2.4 Error Handling & Partial File Cleanup

| Failure Scenario | Handling in `FileTransferManager` |
| --- | --- |
| Missing file passed to `/send` | Validated synchronously via `os.path.isfile()` before spawning a thread; displays `[!] File not found: ...`. |
| Recipient offline / unreachable | `CONNECT_TIMEOUT` or `OSError` on `connect()` is caught in `_send_worker()` and reported via `ui.show_error()`. |
| Peer disconnects mid-transfer | `recv_exact()` raises `EOFError`; `with open(save_path, "wb")` closes the file handle (required on Windows) before `os.remove(save_path)` deletes the partial file. |
| Transfer cancelled or app shuts down | `stop_event` aborts both sender and receiver loops cleanly; receiver deletes the incomplete file. |
