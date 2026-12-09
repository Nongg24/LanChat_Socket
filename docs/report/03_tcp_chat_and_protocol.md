# Report Section 3 — TCP Chat & Protocol

**Owner:** Nguyễn Việt Long (Student ID: 25120096)

## 3.1 Application-Layer Protocol & Framing (`src/protocol.py`)

LanChat uses **TCP (`SOCK_STREAM`)** for chat messages and file transfers because text conversations and files require reliable, in-order delivery without silent packet loss.

Unlike UDP datagrams, TCP exposes an unframed byte stream—the OS may split a single `sendall()` across multiple `recv()` calls or coalesce back-to-back frames into one `recv()`. To preserve message boundaries cleanly:

- **Pipe-delimited wire format (`|` + `\n`):**
  - `HELLO|<username>|<tcp_port>|<status>` (UDP presence)
  - `MSG|<sender>|<text>\n` (TCP chat message; `"|".join(parts[2:])` preserves `|` inside `text`)
  - `FILE|<sender>|<filename>|<size>\n<raw bytes>` (TCP file header + exact binary payload)
  - `BYE|<username>\n` (graceful chat teardown)
- **Validation (`build_*` / `parse_*`):** Builders and parsers validate required fields, disallow `\r` and `\n` in line-framed fields, enforce integer port/size ranges, and raise `ValueError` on malformed input.
- **Exact stream readers:**
  - `recv_line(sock, max_bytes=4096)` reads **1 byte at a time** until `\n` (stripping trailing `\r` and decoding UTF-8) so subsequent frames or binary `FILE` payloads are never over-read.
  - `recv_exact(sock, length)` loops on `sock.recv(length - len(data))` until all `length` bytes arrive, raising `EOFError` if the peer closes mid-stream.

## 3.2 Multi-Peer TCP Chat Architecture (`src/chat.py`)

`ChatManager` coordinates incoming and outgoing chat sessions using one acceptor thread plus per-connection receiver threads, all synchronized by `self.lock`:

- **Acceptor thread (`accept_loop`):** Loops on `self.server_sock.accept()` (`1.0` s timeout so shutdown exits promptly) and spawns a daemon `tcp-recv-<ip>:<port>` thread per incoming TCP connection.
- **Receiver threads (`_recv_loop`):** Read frames via `recv_line()` and dispatch by message type:
  - `FILE`: delegates immediately to `FileTransferManager.receive_file(conn, header=msg)`.
  - `MSG`: registers the socket in `self.conns[sender.lower()]`, appends `(sender, text)` to `self.histories[sender.lower()]`, and either displays the message right away (when `current_peer` is `None` or matches `sender`) or increments `self.unread[sender.lower()]` and prints a `New message from <sender> (<N> unread). Type /chat <sender> to view.` notice.
  - `BYE`: drops the socket, clears active view if needed, and prints `<username> left the chat.`.
- **Active chat switching (`/chat <name|number>`, `/leave`):** `open_chat()` resolves names or 1-based `/list` numbers via `DiscoveryManager.get_peer()`, reuses any existing open connection in `self.conns` (or opens a new one), sets `self.current_peer`, clears `self.unread`, and replays stored `self.histories` to the console. `leave_chat()` sends `BYE|<name>\n`, closes only that peer's socket, and returns to the idle prompt.
- **Lock-ordering safety:** `ChatManager` reads/updates `conns`, `histories`, `unread`, and `current_peer` inside `self.lock`, and always releases `self.lock` before calling `ConsoleUI` methods or blocking socket operations.

## 3.3 Error Handling

| Failure Scenario | Handling in `src/chat.py` / `src/protocol.py` |
| --- | --- |
| Peer offline or port closed | `DiscoveryManager.get_peer()` returning `None` prints `[!] User '<target>' is not online`; `OSError` on `connect()` prints `[!] Could not connect to <peer>` without setting `current_peer`. |
| Connection timeout | `CONNECT_TIMEOUT = 5.0` s on `connect()` catches `OSError` (including `socket.timeout`), closes the socket, and notifies the user. |
| Peer crashes mid-chat (no `BYE`) | `recv_line()` raises `EOFError` / `OSError`; `_remove_conn()` removes the connection once and prints `[*] <peer> disconnected.` without hanging. |
| Malformed or oversized TCP frame | Invalid `parse_message()` payloads log an error and keep the session open; oversized header lines (`> 4096` bytes) raise `ValueError` in `recv_line()` and close that faulty socket. |
| Invalid local message text (`\n` / `\r`) | `build_msg()` validates before `sendall()`, printing `[!] Invalid message: ...` without dropping the healthy TCP connection. |
| Graceful shutdown (`/quit` / `Ctrl+C`) | `shutdown()` sets `stop_event`, sends `BYE` to all open `conns`, calls `shutdown(SHUT_RDWR)` + `close()` via `_close_sock()` on all sockets so blocked `recv()` threads exit immediately. |
