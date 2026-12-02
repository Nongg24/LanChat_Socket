# LanChat Application-Layer Protocol

## 1. Transport Mapping

| Protocol | Port | Purpose |
| --- | --- | --- |
| **UDP** | `9999` (default) | Peer discovery and online status presence broadcasts |
| **TCP** | `5000` (default, configurable via `--port`) | Reliable chat messaging (`MSG`, `BYE`) and binary file transfer (`FILE`) |

---

## 2. UDP Presence Message (`HELLO`) — *Documented by VHL*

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

## 3. TCP File Transfer Framing (`FILE`) — *Documented by VHL*

Sent over a dedicated TCP connection per transfer:

```text
FILE|<sender>|<filename>|<size_in_bytes>\n<raw file bytes>
```

- The header line is terminated by `\n` and read byte-by-byte via `src/protocol.py:recv_line()` so no binary payload bytes are over-read into a line buffer.
- `filename` is sanitized on the receiver (`basename` only, no path traversal).
- Exactly `<size_in_bytes>` raw bytes follow immediately on the same TCP stream; closing the socket before all bytes arrive causes the receiver to delete the partial file.

---

## 4. TCP Chat Messages (`MSG`, `BYE`) — *`[TODO - VL]`*

`[TODO - VL: Document MSG|sender|text, BYE|username, newline framing on TCP chat sockets, recv_exact() / recv_line() usage, and connection lifecycle.]`

```text
MSG|<sender>|<utf-8 text>\n
BYE|<username>\n
```
