# LanChat_Socket — Final Project Report

**Course:** Computer Networks / Socket Programming  
**Project:** LAN Chat & File Sharing (Command-Line P2P Application)  
**Language & Runtime:** Python 3.10+ (tested on Python 3.14.2), native `socket` & `threading` APIs + `prompt_toolkit`  
**Team Members & Responsibilities:**
- **Nguyễn Văn Hoàng Long (Student ID: 25120095):** UDP Peer Discovery & Online Status (`src/discovery.py`, `src/peers.py`, `src/config.py`), TCP File Transfer (`src/filetransfer.py`), UDP Wireshark Analysis
- **Nguyễn Việt Long (Student ID: 25120096):** Application-Layer Protocol & Stream Framing (`src/protocol.py`), Multi-Peer TCP Chat (`src/chat.py`), TCP Wireshark Analysis
- **Tạ Tấn Long (Student ID: 25120097):** Console UI (`src/ui.py`), Command Dispatcher (`src/commands.py`), Entry Point & Integration (`lanchat.py`), Test Plan & Report Compilation

---

## 1. Introduction & Design Goals

LanChat is a decentralized peer-to-peer (P2P) console application for local area networks (LAN/Wi-Fi). Every participant runs the same `lanchat.py` program with no central server. Peers discover one another automatically, maintain an up-to-date online list with presence status (`online` / `away`), exchange real-time text messages across multiple peers simultaneously, and transfer files in the background without interrupting chat.

To match each transport protocol to its strengths, LanChat splits communication across **UDP** and **TCP**:

| Transport | Port | Role | Rationale |
| --- | --- | --- | --- |
| **UDP** (`SOCK_DGRAM`) | `9999` (fixed) | Peer discovery (`HELLO`) & status | Peers do not know each other's IPs beforehand; subnet broadcasts reach all listeners with zero handshake overhead, and occasional lost datagrams self-heal on the next 3 s heartbeat. |
| **TCP** (`SOCK_STREAM`) | `5000` (configurable via `--port`) | Chat (`MSG`, `BYE`) & file transfer (`FILE`) | Chat conversations and binary files require reliable, ordered, corruption-free byte delivery with flow control and explicit connection teardown. |

---

## 2. System Architecture & Concurrency Model

### 2.1 High-Level Component Architecture

```text
                       +-----------------------+
                       |      lanchat.py       |
                       | CLI args, worker pool |
                       |  & graceful shutdown  |
                       +-----------+-----------+
                                   |
                   +---------------+---------------+
                   |                               |
                   v                               v
        +---------------------+         +---------------------+
        |      ConsoleUI      |<--------|  CommandDispatcher  |
        | prompt_toolkit +    |  route  | /list /chat /send   |
        | patch_stdout + Lock |-------->| /leave /status ...  |
        +----------+----------+         +----+-----------+----+
                   ^                         |           |
       show_*()    |                         v           v
      (thread-safe)|              +--------------+   +---------------+
                   +--------------| DiscoveryMgr |   |  ChatManager  |
                   |              |  (UDP 9999)  |   |  (TCP --port) |
                   |              |  + PeerTable |   |  _conns/hist  |
                   |              +------+-------+   +-------+-------+
                   |                     |                   |
                   |                     |    delegates FILE |
                   |                     v                   v
                   |              +------+-------------------+-------+
                   +--------------|        FileTransferManager       |
                                  |  dedicated TCP socket per /send  |
                                  +------------------+---------------+
                                                     |
                                                     v
                                          +---------------------+
                                          |   src/protocol.py   |
                                          | HELLO|MSG|FILE|BYE  |
                                          | recv_line/recv_exact|
                                          +---------------------+
```

### 2.2 Master Thread Model

| Thread | Owner | Waits For | Responsibility |
| --- | --- | --- | --- |
| `Main` | Tấn Long | Keyboard input (`PromptSession.prompt()` or fallback `sys.stdin.readline()`) | Validate CLI arguments, bind sockets via managers, start daemon workers, dispatch commands/messages, guard unhandled errors, and run graceful shutdown on `/quit` or `Ctrl+C` |
| `udp-bcast` | Văn Hoàng Long | `stop_event.wait(3.0)` timer | Periodically broadcast `HELLO\|username\|tcp_port\|status` datagrams via UDP |
| `udp-listen` | Văn Hoàng Long | `recvfrom(1024)` (`1.0 s` timeout) | Receive `HELLO` datagrams, ignore self-broadcasts, refresh `PeerTable`, and expire peers silent for `>= 10.0 s` |
| `tcp-accept` | Việt Long | `accept()` (`1.0 s` timeout) | Accept incoming TCP connections and spawn per-connection receiver threads |
| `tcp-recv-*` / `tcp-chat-*` | Việt Long | `recv_line()` on TCP socket | Read and dispatch `MSG`, `FILE`, and `BYE` frames; update per-peer histories and unread counters |
| `file-send-<filename>` | Văn Hoàng Long | File read & TCP `sendall()` | Stream file chunks over an isolated TCP connection without blocking interactive chat |

### 2.3 Synchronization & Deadlock Prevention

All shared mutable structures are protected by per-component `threading.Lock()` instances:
- `PeerTable._lock`: protects `_peers` and `_last_order`.
- `DiscoveryManager._lock`: protects `_status`, `_send_sock`, and warning/close flags.
- `ChatManager._lock`: protects `_current_peer`, `_conns`, `_histories`, `_unread`, and `_sockets`.
- `FileTransferManager._lock`: protects unique file creation (`"xb"`) in `downloads/` and `_threads`.
- `ConsoleUI._lock`: serializes all stdout output across threads.

**Lock-ordering rule:** Every manager computes notices or snapshots state inside its own lock and **releases the lock before calling `ConsoleUI` or executing blocking socket I/O**, eliminating lock-order inversion deadlocks with `ConsoleUI._lock`.

---

## 3. Application-Layer Protocol & Stream Framing (`src/protocol.py`)

TCP exposes a continuous byte stream with no message boundaries—multiple frames can coalesce into a single `recv()`, or one frame can split across segments. LanChat defines a pipe-delimited (`|`) wire protocol terminated by `\n` on TCP:

| Message | Transport | Wire Format | Notes |
| --- | --- | --- | --- |
| `HELLO` | UDP | `HELLO\|<username>\|<tcp_port>\|<status>` | Required 4 fields; `tcp_port` in `1..65535`; `status` in `{online, away}` |
| `MSG` | TCP | `MSG\|<sender>\|<utf-8 text>\n` | `text` rejects `\r`/`\n` and preserves `\|` via `split("\|")` + `"\|".join(parts[2:])` |
| `FILE` | TCP | `FILE\|<sender>\|<filename>\|<size_in_bytes>\n<raw bytes>` | Exact `<size_in_bytes>` binary payload follows immediately after `\n` |
| `BYE` | TCP | `BYE\|<username>\n` | Graceful chat exit / shutdown signal |

**Exact Framing Readers:**
- `recv_line(sock, max_bytes=4096)` reads **one byte at a time** until `\n` (stripping trailing `\r\n` and rejecting oversized headers > 4096 bytes), guaranteeing that binary `FILE` bytes following the header remain unread in the kernel buffer.
- `recv_exact(sock, length)` loops `sock.recv(length - len(chunks))` until all `length` bytes arrive or raises `EOFError` on premature disconnect (while `FileTransferManager.receive_file()` streams large files in bounded `64 KB` chunks to avoid buffering the entire payload in memory and to check `stop_event` between chunks).

---

## 4. Peer Discovery & Online Status (Văn Hoàng Long)

`DiscoveryManager` (`src/discovery.py`) creates two UDP sockets inside `__init__` so port-binding issues surface immediately:

1. **Listener (`_listen_sock`):** Sets `SO_REUSEADDR = 1` (and `SO_REUSEPORT = 1` where supported) **before** `bind(("", 9999))` so multiple local instances on the same PC can share UDP `9999`. A `1.0 s` timeout wakes `listen_loop()` regularly to expire timed-out peers (`PEER_TIMEOUT = 10.0 s`) and check `stop_event`. Windows `ConnectionResetError` (`WinError 10054`) from ICMP Port Unreachable is caught so discovery never stops.
2. **Sender (`_send_sock`):** Broadcasts every `3.0 s` (`BROADCAST_INTERVAL`) and immediately upon `/status <online|away>`. If `255.255.255.255` fails with `OSError` (e.g., offline laptop with no default gateway), `send_presence()` automatically falls back to `127.255.255.255` and notifies the user once.
3. **Peer Directory (`src/peers.py`):** `PeerTable` filters out self-broadcasts (`username == self.name and tcp_port == self.tcp_port`), emits `is now online`, `is now <status>`, and `went offline` notices, and snapshots sorted peer keys in `_last_order` so `/chat <number>` matches the most recent `/list` output.

---

## 5. Multi-Peer TCP Chat (Việt Long)

`ChatManager` (`src/chat.py`) listens on `--port` (`listen(16)`, `TCP_ACCEPT_TIMEOUT = 1.0 s`) and maintains persistent connections for multiple peers simultaneously:

- **Connection reuse & view switching:** `/chat <name|number>` resolves the peer via `DiscoveryManager.get_peer()`. If a socket already exists in `_conns[peer_key]`, `open_chat()` switches `_current_peer` without opening a duplicate TCP connection; otherwise it connects (`TCP_CONNECT_TIMEOUT = 5.0 s`) and starts a daemon `tcp-chat-<peer>` receiver thread.
- **Unread notifications & history replay:** Incoming `MSG` frames are always appended to `_histories[peer_key]`. If the user has no active partner or is chatting with that sender, the message prints immediately (`[sender] text`). If the user is chatting with someone else, `_unread[peer_key]` increments and `ConsoleUI` prints `[*] New message from <sender> (<N> unread). Type /chat <sender> to view.`. Switching to that peer clears `_unread` and replays stored history.
- **Teardown & error recovery:** `/leave` sends `BYE|<name>\n` and closes only the active peer's socket via `shutdown(SHUT_RDWR)` + `close()`. Abrupt peer crashes raise `EOFError` / `OSError` in `_recv_loop()`, removing the socket once and printing `[*] <peer> disconnected.`. Local messages containing `\n`/`\r` fail validation in `build_msg()` before `sendall()`, preserving the healthy connection.

---

## 6. Non-Blocking TCP File Transfer (Văn Hoàng Long)

`FileTransferManager` (`src/filetransfer.py`) isolates file transfers from chat connections so large transfers never block interactive messages:

- **Sender (`send_file`):** Validates file existence, regular-file status, readability, and wire-header safety synchronously on the calling thread, then spawns a daemon `file-send-<filename>` thread that opens a dedicated TCP connection (`TCP_CONNECT_TIMEOUT = 5.0 s`, `TCP_IO_TIMEOUT = 30.0 s`), transmits `FILE|<sender>|<filename>|<size>\n`, and streams `64 KB` (`65536`-byte) chunks while emitting progress via `ConsoleUI.show_progress()` every `10%` and at `100%  Done.` (including 0-byte files).
- **Receiver (`receive_file`):** Invoked by `ChatManager._recv_loop()` when a `FILE` header arrives. `sanitize_filename()` strips directory paths (`..`, `/`, `\`) to prevent path traversal outside `downloads/`. `_open_unique_file()` uses exclusive creation (`"xb"`) under `self._lock` to generate `name (1).ext`, `name (2).ext`, ... on collisions, and streams incoming payload data in bounded `64 KB` chunks while checking `stop_event` between reads.
- **Partial-file cleanup:** On `EOFError`, timeout, cancellation (`stop_event`), or size mismatch, the file handle is closed **before** calling `saved_path.unlink(missing_ok=True)` (required on Windows to avoid `PermissionError`), ensuring corrupted partial files are never left in `downloads/`.

---

## 7. Console UI, Command Routing & Integration (Tấn Long)

### 7.1 Non-Blocking Console UI (`src/ui.py`)

Because a console application shares a single stdout stream across threads, `ConsoleUI` uses `prompt_toolkit.PromptSession` inside `with patch_stdout():` (selected over manual key-by-key redraw in `option_b_manual_redraw.py` for full line-editing, Unicode, and cross-platform support):

- When a background thread prints a chat message, discovery notice, or file progress line while the user is mid-sentence at `> `, `patch_stdout()` erases the active prompt line, outputs the incoming line above it, and redraws `> <half-typed text>` intact.
- `ConsoleUI._lock` serializes `show_message()`, `show_system()`, `show_chat()`, `show_error()`, and `show_progress()` so concurrent threads never interleave characters.
- `_get_session()` initializes `PromptSession()` lazily only when stdin/stdout are TTYs (and accepts an injectable `session`), falling back cleanly to `sys.stdin.readline()` in non-interactive or headless test environments without raising `NoConsoleScreenBufferError`.
- `_handle_line()` wraps command execution in a global `try...except Exception` guard so handler errors display `[!] Error: ...` without exiting the REPL.

### 7.2 Command Dispatcher (`src/commands.py`) & Entry Point (`lanchat.py`)

- `CommandDispatcher.dispatch(text)` routes plain text to `ChatManager.send_message()` and parses `/list`, `/chat <name|number>`, `/send <file>` (stripping surrounding `"` or `'` quotes), `/leave`, `/status <online|away>`, `/help`, and `/quit`, showing concise usage/help messages on invalid commands.
- `lanchat.py` validates `--name` (non-empty, no `|`, `\r`, `\n`), `--port` (`1..65535`), and `--bcast` (valid IPv4) via `parse_args()`; binds sockets synchronously before starting `udp-bcast`, `udp-listen`, and `tcp-accept` daemon workers wrapped in `_run_worker()`; and handles `/quit`, `EOFError`, and `Ctrl+C` (`KeyboardInterrupt`) in a unified `finally:` block (`ui.stop()`, `stop_event.set()`, `safe_shutdown(chat, ui)`, `safe_shutdown(discovery, ui)`, thread joins, and `[*] Bye!`).

---

## 8. Wireshark Packet Analysis

Detailed capture procedures and packet-level explanations are maintained in [docs/wireshark/udp_broadcast_analysis.md](../wireshark/udp_broadcast_analysis.md) and [docs/wireshark/tcp_handshake_analysis.md](../wireshark/tcp_handshake_analysis.md):

### 8.1 UDP Broadcast Discovery (`udp.port == 9999`)

- Capturing on the active LAN/Wi-Fi adapter (or Npcap Loopback Adapter with `--bcast 127.255.255.255`) shows Ethernet destination `ff:ff:ff:ff:ff:ff`, IPv4 destination `255.255.255.255` (or `127.255.255.255`), UDP destination port `9999`, and payload `HELLO|Alice|5001|online` every ~`3.0 s`, plus immediate out-of-cycle `HELLO|Alice|5001|away` upon `/status away`.
- *Screenshot slot:* `docs/wireshark/udp_broadcast_hello.png` *(capture on LAN/Loopback before final PDF export)*.

### 8.2 TCP Three-Way Handshake & Chat Framing (`tcp.port == 5002`)

- Running `/chat Bob` triggers `[SYN]` -> `[SYN, ACK]` -> `[ACK]` between Alice's ephemeral port and Bob's listening port `5002` (with MSS and Window Scale options).
- Sending `Hello Bob` transmits `MSG|Alice|Hello Bob\n` (`20` bytes) in `[PSH, ACK]`, advancing `Ack` by `20`. Switching chats reuses the `ESTABLISHED` socket in `_conns` without another handshake, and `/leave` sends `BYE|Alice\n` followed by `[FIN, ACK]` teardown.
- *Screenshot slot:* `docs/wireshark/tcp_three_way_handshake.png` *(capture on LAN/Loopback before final PDF export)*.

---

## 9. Problems Faced & Solutions Summary

Full per-module tables are recorded in [docs/problems_log.md](../problems_log.md). Key cross-cutting engineering fixes included:

1. **Multi-instance UDP port sharing (`WinError 10048`):** Enabled `SO_REUSEADDR` (and `SO_REUSEPORT` where supported) before `bind(("", 9999))`, plus offline fallback to `127.255.255.255` and `ConnectionResetError` (`WinError 10054`) tolerance on Windows.
2. **Binary over-read on TCP `FILE` headers:** Replaced buffered reads with byte-by-byte `recv_line()` so binary payloads immediately following `\n` stay untouched, and closed open file handles before `unlink()` on Windows partial-file cleanup.
3. **Multi-peer socket retention & teardown:** Cached per-peer sockets in `ChatManager._conns` so switching chats keeps background conversations alive, and used `shutdown(SHUT_RDWR)` before `close()` so blocked `recv()` threads exit immediately.
4. **Lock-ordering deadlocks:** Standardized lock release before `ConsoleUI` output or blocking I/O across all modules.
5. **Non-blocking console UI & headless portability:** Used `prompt_toolkit` (`PromptSession` + `patch_stdout()`) with `ConsoleUI._lock`, quote stripping for Windows `/send` paths, lazy `PromptSession` initialization with `stdin.readline()` fallback, and global exception guards in `ConsoleUI` and `lanchat.py`.

---

## 10. Testing & Verification

See [docs/TEST_REPORT.md](../TEST_REPORT.md) and [tests/manual_test_plan.md](../../tests/manual_test_plan.md) for the complete test matrix and results:

- **Automated Test Suite (`python -m pytest -v` on Windows, Python 3.14.2, pytest 9.2.0):**
  - `tests/test_protocol.py`: **26 passed**
  - `tests/test_discovery.py`: **7 passed**
  - `tests/test_filetransfer.py`: **11 passed**
  - `tests/test_chat.py`: **8 passed**
  - `tests/test_ui_and_commands.py`: **8 passed**
  - **Total:** **60 passed (0 failed)**
- **Multi-Instance Subprocess Verification (`lanchat.py`):** Verified 3 concurrent localhost instances (`Alice :5001`, `Bob :5002`, `Charlie :5003`) across discovery, `/status`, malformed UDP tolerance, `/chat <number>`, unread counters & history replay, `/leave`, 2 MB concurrent file transfer with SHA-256 verification and `(1)` collision naming, CLI/command error handling, and `/quit` clean exit (`[*] Bye!`).
- **Remaining physical checks:** Multi-machine LAN/Wi-Fi run (`D-02` / `U-06` across 2 physical PCs) and attaching the 2 Wireshark `.png` captures in `docs/wireshark/`.

---

## 11. Conclusion

LanChat_Socket meets all functional and technical requirements of the project brief: automatic UDP peer discovery and status tracking, reliable multi-peer TCP chat with unread notifications, concurrent non-blocking TCP file transfers with progress and partial-file cleanup, a responsive console UI that preserves typed input during background activity, and clean error handling verified by 60 automated tests and multi-process end-to-end execution.
