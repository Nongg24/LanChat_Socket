# LanChat Architecture

## 1. System Overview

LanChat is a decentralized **peer-to-peer (P2P)** command-line chat and file-sharing application written in Python using native **UDP** and **TCP** sockets. Every user runs the same `lanchat.py` program with no central server:

- **UDP (`9999`)** handles peer discovery and online-status presence (`HELLO`) via periodic subnet broadcasts (`255.255.255.255`, or `--bcast 127.255.255.255` for offline loopback testing).
- **TCP (`--port`, default `5000`)** handles reliable, ordered chat messaging (`MSG`, `BYE`) over persistent per-peer sockets and binary file transfers (`FILE`) over dedicated per-transfer sockets so large files never block interactive chatting.

```text
                       +-----------------------+
                       |      lanchat.py       |
                       | CLI args, 3 daemon    |
                       | threads & shutdown    |
                       +-----------+-----------+
                                   |
                   +---------------+---------------+
                   |                               |
                   v                               v
        +---------------------+         +---------------------+
        |      ConsoleUI      |<--------|  CommandDispatcher  |
        | prompt_toolkit +    |  route  | /list /chat /send   |
        | patch_stdout + lock |-------->| /leave /status ...  |
        +----------+----------+         +----+-----------+----+
                   ^                         |           |
       show_*()    |                         v           v
      (thread-safe)|              +--------------+   +---------------+
                   +--------------| DiscoveryMgr |   |  ChatManager  |
                   |              |  (UDP 9999)  |   |  (TCP --port) |
                   |              |  + PeerTable |   |  conns/hist   |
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

### Cross-Module Collaboration & Lock-Ordering Discipline

1. `lanchat.py` binds the UDP listen socket (`DiscoveryManager`) and TCP listen socket (`ChatManager`) synchronously during `__init__` so port conflicts fail fast before any background threads start.
2. `Main` runs `ConsoleUI.run_loop(dispatcher.dispatch)`, keeping the prompt at the bottom of the terminal while background threads (`broadcast_loop`, `listen_loop`, `accept_loop`, `tcp-recv-*`/`tcp-chat-*`, `file-send-*`) emit notices, chat lines, and progress updates through `ConsoleUI`'s thread-safe API.
3. Every manager (`PeerTable`, `DiscoveryManager`, `ChatManager`) snapshots shared state inside its own `threading.Lock()` (`self.lock`) and **releases that lock before calling `ConsoleUI` or performing blocking socket I/O**, eliminating lock-order inversion deadlocks with `ConsoleUI.lock`.

---

## 2. Master Thread Model

| Thread | Owner | Waits For | Responsibility |
| --- | --- | --- | --- |
| `Main` | Tấn Long | Keyboard input via `PromptSession.prompt()` (or fallback `sys.stdin.readline()`) | Parse CLI arguments, initialize managers & daemon threads, dispatch commands/messages through `CommandDispatcher`, guard against unhandled command errors, and run shutdown on `/quit` or `Ctrl+C` |
| `broadcast_loop` | Văn Hoàng Long | `stop_event.wait(3.0)` timer | Periodically broadcast `HELLO\|name\|tcp_port\|status` datagrams via UDP |
| `listen_loop` | Văn Hoàng Long | `recvfrom(1024)` (`1 s` timeout) | Receive `HELLO` datagrams, ignore own broadcasts, refresh `PeerTable`, prune expired peers (`>= 10.0 s`) |
| `tcp-accept` (`accept_loop`) | Việt Long | `accept()` (`1 s` timeout) | Accept incoming TCP chat/file connections and spawn per-connection receiver threads |
| `tcp-recv-<ip>:<port>` / `tcp-chat-<peer>` (`_recv_loop`) | Việt Long | `recv_line()` on TCP socket | Dispatch incoming `MSG`, `FILE`, and `BYE` frames; update per-peer histories and unread counters |
| `file-send-<filename>` (one per transfer) | Văn Hoàng Long | Disk I/O & TCP socket send | Stream file bytes over an isolated TCP connection without blocking chat |

### Shared State & Synchronization

| Component | Lock / Primitive | Protected Data |
| --- | --- | --- |
| `PeerTable` (`src/peers.py`) | `self.lock` (`threading.Lock`) | `peers` (`dict` of `Peer`), `last_order` (stable `/list` row mapping) |
| `DiscoveryManager` (`src/discovery.py`) | `self.lock` (`threading.Lock`) | `status`, `send_sock` |
| `ChatManager` (`src/chat.py`) | `self.lock` (`threading.Lock`) | `current_peer`, `conns`, `histories`, `unread`, `all_sockets` |
| `ConsoleUI` (`src/ui.py`) | `self.lock` (`threading.Lock`) | Standard output writes (`show_message`, `show_system`, `show_chat`, `show_error`, `show_progress`) |
| Global lifecycle (`lanchat.py`) | `stop_event` (`threading.Event`) | Signals all background loops and active file transfers to stop cleanly on shutdown |

---

## 3. Peer Discovery & Online Status Architecture (Văn Hoàng Long)

### 3.1 Socket Design (`src/discovery.py`)

`DiscoveryManager` separates sending and receiving into two UDP (`SOCK_DGRAM`) sockets configured during `__init__` so port conflicts fail immediately at startup:

1. **Listener socket (`listen_sock`)**:
   - Sets `SO_REUSEADDR = 1` (and `SO_REUSEPORT = 1` when exposed by the OS) **before** calling `bind(("", 9999))`. This allows multiple LanChat instances on the same host (e.g., `--port 5001`, `--port 5002`) to receive broadcasts on UDP port `9999`.
   - Sets `SO_BROADCAST = 1` and `settimeout(1.0)` so `listen_loop()` wakes up every second to expire timed-out peers and check `stop_event`.
   - Explicitly ignores Windows `ConnectionResetError` (`WinError 10054`) raised on unconnected UDP sockets after local ICMP Port Unreachable responses.

2. **Sender socket (`send_sock`)**:
   - Dedicated unbound UDP socket with `SO_BROADCAST = 1`.
   - Protected by `self.lock` because both the `broadcast_loop` background thread and `/status <online|away>` on the Main thread call `send_presence()`.
   - Targets `(self.bcast_addr, self.udp_port)` (defaults to `255.255.255.255:9999`, or `--bcast 127.255.255.255` for offline single-machine testing).

### 3.2 Thread-Safe Peer Directory (`src/peers.py`)

`PeerTable` maintains discovered peers in `self.peers` keyed by lowercase username protected by `self.lock`:

- **Timeout expiration**: `remove_expired()` removes any peer whose `now - last_seen >= 10.0` seconds.
- **Lock-ordering safety**: Online, status-change (`online` ↔ `away`), and offline notices are collected inside `self.lock` and dispatched to `ConsoleUI.show_system()` **after releasing `self.lock`**, preventing lock-order inversion deadlocks between `PeerTable.lock` and `ConsoleUI.lock`.
- **Stable `/list` numbering**: `list_peers()` sorts peers alphabetically by `name.lower()` and snapshots the ordered keys in `self.last_order` so `/chat <number>` resolves the exact row the user just saw even if another peer joins moments later.

---

## 4. File Transfer Architecture (Văn Hoàng Long)

### 4.1 Concurrency & Isolation (`src/filetransfer.py`)

To satisfy the requirement that **chatting must remain responsive while large files transfer**, `FileTransferManager` runs each outgoing transfer on its own dedicated TCP connection and daemon thread (`file-send-<filename>`):

- **Sender flow**:
  1. Checks `os.path.isfile(filepath)` and builds the `FILE|<sender>|<filename>|<size>\n` header on the calling thread for immediate error feedback.
  2. Spawns a daemon thread (`_send_worker`) that opens a fresh `SOCK_STREAM` socket to `(peer.ip, peer.tcp_port)` (`CONNECT_TIMEOUT = 5.0` s).
  3. Writes the header line, then streams raw file bytes in `64 KB` (`65536` byte) chunks while reporting progress every 10% via `ConsoleUI.show_progress()`.
  4. Checks `stop_event` before every chunk so shutdown aborts promptly.

- **Receiver flow**:
  1. `ChatManager._recv_loop()` reads the header line via `protocol.recv_line()` (one byte at a time until `\n` so binary payload bytes following the header are never over-read).
  2. When `type == FILE`, `ChatManager` delegates the socket directly to `FileTransferManager.receive_file(conn, header=msg)`.
  3. `receive_file()` uses `os.path.basename(...)` (after normalizing `\` to `/`) and rejects empty, `.`, or `..` names so writes cannot escape `downloads/`.
  4. Reads exact payload chunks via `protocol.recv_exact(sock, min(self.chunk_size, size - received))` into `downloads/<filename>` inside a `with open(save_path, "wb") as f:` block.
  5. On any `EOFError`, `OSError`, or `ValueError`, the `with` block closes the file handle **before** `os.remove(save_path)` deletes the partial file (required on Windows to avoid `PermissionError` when deleting an open file).

---

## 5. TCP Chat Architecture (Việt Long)

`ChatManager` (`src/chat.py`) listens on `--port` (`SOCK_STREAM`, `SO_REUSEADDR = 1`, `1.0` s accept timeout) and manages concurrent multi-peer conversations:

- **Persistent per-peer sockets (`conns`)**: Opening a chat via `/chat <name|number>` reuses an existing socket in `self.conns` or opens a new TCP connection (`CONNECT_TIMEOUT = 5.0` s) and spawns a daemon `tcp-chat-<peer>` receiver thread. Switching between peers does not drop background sockets.
- **Incoming frame dispatch (`_recv_loop`)**: Reads newline-delimited headers via `protocol.recv_line(conn, MAX_LINE_BYTES)`:
  - `MSG`: appends `(sender, text)` to `self.histories[key]` and either prints immediately via `ui.show_chat()` (if `current_peer` is `None` or matches `sender`) or increments `self.unread[key]` and prints a `New message from <sender> (<N> unread)` notice.
  - `FILE`: delegates immediately to `FileTransferManager.receive_file()`.
  - `BYE` / abrupt `EOFError`: removes the socket via `_remove_conn()`, clears `self.current_peer` if active, and prints `<peer> left the chat.` or `<peer> disconnected.`.
- **History replay & clean teardown**: Switching to a peer clears its `unread` count and replays `histories[key]`. `/leave` transmits `BYE|<name>\n` and closes only that peer's socket via `_close_sock()` (`shutdown(SHUT_RDWR)` + `close()`).

---

## 6. Console UI & Integration (Tấn Long)

### 6.1 Non-Blocking Console UI (`src/ui.py`)

`ConsoleUI` solves the terminal concurrency problem where incoming messages/notices overwrite the user's half-typed input line:

- **Interactive mode (`PromptSession` + `patch_stdout()`)**: Inside `run_loop()`, `patch_stdout()` wraps `sys.stdout` so any background thread calling `print()` automatically erases the active prompt line, writes the incoming line above it, and redraws `> <half-typed text>` cleanly without losing typed characters.
- **Thread-safe output API (`self.lock`)**: All modules emit output exclusively through `ConsoleUI`'s standardized methods—`show_message()`, `show_system()` (`[*]`), `show_chat()` (`[sender]`), `show_error()` (`[!]`), and `show_progress()`—serialized by `self.lock` so concurrent threads never interleave partial lines.
- **Lazy initialization & non-TTY fallback**: `_get_session()` instantiates `PromptSession()` lazily inside `run_loop()` only when `sys.stdin` and `sys.stdout` are TTYs (and accepts an injected `session` for testing). In headless/piped environments (or when Windows lacks a console screen buffer), `ConsoleUI` falls back cleanly to `sys.stdin.readline()` without raising `NoConsoleScreenBufferError`.
- **Global exception guard**: `_handle_line()` wraps `on_input(text)` in `try...except Exception`, printing `[!] Error: ...` and keeping the REPL alive.

### 6.2 Command Routing (`src/commands.py`)

`CommandDispatcher.dispatch(text)` separates chat lines from slash commands:

- Input not starting with `/` is routed to `ChatManager.send_message(text)`.
- Slash commands are split (`maxsplit=1`), lowercased, and routed to `/help`, `/quit` (returns `False` to exit `run_loop`), `/list`, `/status <online|away>`, `/chat <name|number>`, `/send <file>` (stripping surrounding `"` or `'` quotes), and `/leave`. Unknown commands display a short help hint without crashing.

### 6.3 Application Lifecycle (`lanchat.py`)

1. **`parse_args()`**: Validates `--name` (non-empty, no `|`, `\r`, `\n`) and `--port` (`1..65535`), and parses `--bcast` (default `255.255.255.255`).
2. **Startup**: Constructs `DiscoveryManager`, `ChatManager`, and `CommandDispatcher` (binding UDP/TCP ports immediately so conflicts fail fast), then launches 3 daemon worker threads (`discovery.broadcast_loop`, `discovery.listen_loop`, `chat.accept_loop`).
3. **Graceful shutdown (`finally`)**: On `/quit`, `EOFError`, or `Ctrl+C` (`KeyboardInterrupt`), `lanchat.py` calls `ui.stop()`, sets `stop_event`, calls `chat.shutdown()` (sending `BYE` and closing all TCP sockets) and `discovery.shutdown()` (closing UDP sockets), and prints `[*] Bye!`.
