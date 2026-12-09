# LanChat Application-Layer Protocol

## 1. Transport Mapping

| Protocol | Port | Purpose |
| --- | --- | --- |
| **UDP** | `9999` (default) | Peer discovery and online status presence broadcasts |
| **TCP** | `5000` (default, configurable via `--port`) | Reliable chat messaging (`MSG`, `BYE`) and binary file transfer (`FILE`) |

---

## 2. UDP Presence Message (`HELLO`) — *Documented by Văn Hoàng Long*

Sent every `3.0` seconds as a single UTF-8 UDP datagram (and immediately on `/status` change):

```text
HELLO|<username>|<tcp_port>|<status>
```

| Field | Constraints | Example |
| --- | --- | --- |
| Type | Literal `HELLO` | `HELLO` |
| `username` | Non-empty UTF-8 string; must not contain `\|`, `\r`, or `\n` | `Quan` |
| `tcp_port` | Integer `1..65535` | `5000` |
| `status` | Required: `online` or `away` (case-insensitive on receipt, normalized to lowercase) | `online` |

---

## 3. TCP File Transfer Framing (`FILE`) — *Documented by Văn Hoàng Long*

Sent over a dedicated TCP connection per transfer:

```text
FILE|<sender>|<filename>|<size_in_bytes>\n<raw file bytes>
```

- The header line is terminated by `\n` and read byte-by-byte via `src/protocol.py:recv_line()` so no binary payload bytes are over-read into a line buffer.
- `filename` is reduced to its basename (`os.path.basename(...)`) on the receiver so writes stay inside `downloads/`.
- Exactly `<size_in_bytes>` raw bytes are read via `recv_exact()` on the same TCP stream; closing the socket before all bytes arrive causes the receiver to delete the partial file.

---

## 4. TCP Chat Messages (`MSG`, `BYE`) — *Documented by Việt Long*

Chat sessions run over persistent TCP (`SOCK_STREAM`) connections opened on demand by `/chat <name|number>` and accepted concurrently by `ChatManager.accept_loop()`. Each control or chat frame is UTF-8 encoded and terminated by `\n`:

```text
MSG|<sender>|<utf-8 text>\n
BYE|<username>\n
```

### 4.1 Message Fields

| Message | Field | Constraints | Example |
| --- | --- | --- | --- |
| `MSG` | Type | Literal `MSG` | `MSG` |
| `MSG` | `sender` | Non-empty UTF-8 display name; must not contain `\|`, `\r`, or `\n` | `Alice` |
| `MSG` | `text` | UTF-8 text; must not contain `\r` or `\n`; `\|` is preserved via `split("\|")` + `"\|".join(parts[2:])` | `Check A\|B` |
| `BYE` | Type | Literal `BYE` | `BYE` |
| `BYE` | `username` | Non-empty sender name; must not contain `\|`, `\r`, or `\n` | `Alice` |

### 4.2 Framing & Stream Reads (`src/protocol.py`)

- **Why `\n` + `recv_line()` / `recv_exact()`:** TCP is an unframed byte stream, so two `MSG` frames can coalesce in one `recv()` or a single frame can split across multiple TCP segments.
- **Header/chat lines:** `recv_line(sock, max_bytes=4096)` reads byte-by-byte until `\n` (stripping trailing `\r` and rejecting lines longer than `4096` bytes with `ValueError`), ensuring the next frame or binary `FILE` payload starts at the exact byte boundary.
- **Fixed-size binary reads:** `recv_exact(sock, length)` loops `sock.recv(length - len(data))` until all `length` bytes arrive or raises `EOFError` if the peer closes early.

### 4.3 Connection Lifecycle

1. Peer A runs `/chat <name|number>` (if no open TCP socket is cached for that peer yet) and connects to Peer B's `tcp_port` (`CONNECT_TIMEOUT = 5.0` s). Both sides keep the TCP socket open in `ChatManager.conns` so either peer can send `MSG` frames at any time and switch views without dropping background conversations.
2. When a peer receives a `MSG` from someone other than `current_peer`, `ChatManager` appends it to `histories`, increments `unread`, and notifies the console.
3. On `/leave` or shutdown (`/quit` / `Ctrl+C`), the sender writes `BYE|<username>\n` and closes the socket cleanly. An abrupt crash without `BYE` raises `EOFError` / `OSError` in `_recv_loop()`, which removes the socket and prints `<peer> disconnected.`.

