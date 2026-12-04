# LanChat Architecture

## 1. System Overview

`[TODO - TL: Summarize the overall peer-to-peer architecture, entry point (lanchat.py), ConsoleUI + CommandDispatcher flow, and how DiscoveryManager, ChatManager, and FileTransferManager collaborate.]`

---

## 2. Master Thread Model

`[TODO - TL: Merge VHL's UDP/File threads below with VL's TCP chat threads and TL's Main keyboard loop into the final unified thread table.]`

| Thread | Owner | Waits For | Responsibility |
| --- | --- | --- | --- |
| Main | TL | `[TODO - TL]` | `[TODO - TL]` |
| `udp-bcast` | VHL | `stop_event.wait(3.0)` timer | Periodically broadcast `HELLO\|name\|tcp_port\|status` datagrams via UDP |
| `udp-listen` | VHL | `recvfrom(1024)` (1 s timeout) | Receive `HELLO` datagrams, ignore own broadcasts, refresh `PeerTable`, prune expired peers |
| `tcp-accept` | VL | `accept()` (`1 s` timeout) | Accept incoming TCP chat/file connections and spawn per-connection receiver threads |
| `tcp-recv-*` / `tcp-chat-*` | VL | `recv_line()` on TCP socket | Dispatch incoming `MSG`, `FILE`, and `BYE` frames; update per-peer histories and unread counters |
| `file-send-<filename>` (one per transfer) | VHL | Disk I/O & TCP socket send | Stream file bytes over an isolated TCP connection without blocking chat |

---

## 3. Peer Discovery & Online Status Architecture (VHL)

### 3.1 Socket Design (`src/discovery.py`)

`DiscoveryManager` separates sending and receiving into two UDP (`SOCK_DGRAM`) sockets configured during `__init__` so port conflicts fail immediately at startup:

1. **Listener socket (`_listen_sock`)**:
   - Sets `SO_REUSEADDR = 1` (and `SO_REUSEPORT = 1` when exposed by the OS) **before** calling `bind(("", 9999))`. This allows multiple LanChat instances on the same host (e.g., `--port 5001`, `--port 5002`) to receive broadcasts on UDP port `9999`.
   - Sets `SO_BROADCAST = 1` and `settimeout(1.0)` so `listen_loop()` wakes up every second to expire timed-out peers and check `stop_event`.
   - Explicitly ignores Windows `ConnectionResetError` (`WinError 10054`) raised on unconnected UDP sockets after local ICMP Port Unreachable responses.

2. **Sender socket (`_send_sock`)**:
   - Dedicated unbound UDP socket with `SO_BROADCAST = 1`.
   - Protected by `self._lock` because both the `udp-bcast` background thread and `/status <online|away>` on the Main thread call `send_presence()`.

3. **Broadcast & Offline Fallback**:
   - Primary target defaults to `255.255.255.255:9999` (configurable via `--bcast`).
   - If `sendto()` raises `OSError` (for example `ENETUNREACH` on an offline laptop without a default route), `send_presence()` automatically falls back to `127.255.255.255:9999` and emits a one-time system notice.

### 3.2 Thread-Safe Peer Directory (`src/peers.py`)

`PeerTable` maintains discovered peers in a dictionary keyed by lowercase username (`dict[str, Peer]`) protected by `threading.Lock()`:

- **Timeout expiration**: `remove_expired()` removes any peer whose `now - last_seen >= 10.0` seconds.
- **Lock-ordering safety**: Online, status-change (`online` ↔ `away`), and offline notices are collected inside `self._lock` and dispatched to `ConsoleUI.show_system()` **after releasing `self._lock`**, preventing lock-order inversion deadlocks between `PeerTable._lock` and `ConsoleUI._lock`.
- **Stable `/list` numbering**: `list_peers()` sorts peers deterministically by `(name.lower(), ip, tcp_port)` and snapshots the ordered keys in `_last_order` so `/chat <number>` resolves the exact row the user just saw even if another peer joins moments later.

---

## 4. File Transfer Architecture (VHL)

### 4.1 Concurrency & Isolation (`src/filetransfer.py`)

To satisfy the requirement that **chatting must remain responsive while large files transfer**, `FileTransferManager` runs each outgoing transfer on its own dedicated TCP connection and daemon thread (`file-send-<filename>`):

- **Sender flow**:
  1. Validates file existence, regular-file status, readability, and wire-header safety on the calling thread for immediate error feedback.
  2. Spawns a daemon thread that opens a fresh `SOCK_STREAM` socket to `(peer.ip, peer.tcp_port)` (`TCP_CONNECT_TIMEOUT = 5.0` s, `TCP_IO_TIMEOUT = 30.0` s).
  3. Writes the newline-terminated header `FILE|<sender>|<filename>|<size>\n`, then streams raw file bytes in `64 KB` (`65536` byte) chunks while reporting progress milestones via `ConsoleUI.show_progress()`.
  4. Checks `stop_event` before every chunk so shutdown aborts promptly.

- **Receiver flow**:
  1. `ChatManager.accept_loop()` reads the header line via `protocol.recv_line()` (one byte at a time until `\n` so binary payload bytes following the header are never over-read).
  2. When `type == FILE`, `ChatManager` delegates the socket directly to `FileTransferManager.receive_file(conn, header=parsed)`.
  3. `sanitize_filename()` strips path components (`..`, `/`, `\`) and rejects disallowed characters so writes cannot escape `downloads/`.
  4. `_open_unique_file()` uses `open(..., "xb")` under `self._lock`, appending ` (1)`, ` (2)`, ... on filename collisions.
  5. Reads in bounded chunks until `expected_size` bytes are written, flushes, closes the handle, and verifies `saved_path.stat().st_size == expected_size`.
  6. On any `EOFError`, `InterruptedError`, `socket.timeout`, or `OSError`, the file handle is closed **before** `saved_path.unlink(missing_ok=True)` deletes the partial file (required on Windows to avoid `PermissionError` when deleting an open file).

---

## 5. Console UI & Integration (TL)

`[TODO - TL: Document ConsoleUI (prompt_toolkit + patch_stdout, _lock), CommandDispatcher routing, and graceful shutdown sequence in lanchat.py.]`
