# Wireshark Analysis — TCP Three-Way Handshake (Việt Long)

**Owner:** Nguyễn Việt Long (Student ID: 25120096)

## 1. Capture Setup

1. Start Wireshark before opening a chat session.
2. Select the active LAN/Wi-Fi adapter (or **Adapter for loopback traffic capture** / `Npcap Loopback Adapter` for local multi-instance testing).
3. Filter by the target peer's TCP listen port (default `5000` or custom `--port`, e.g., `5002`):
   ```text
   tcp.port == 5002
   ```
4. Run two instances:
   ```powershell
   python lanchat.py --name Alice --port 5001
   python lanchat.py --name Bob --port 5002
   ```
5. On Alice, run `/chat Bob`, send `Hello Bob`, wait for a reply, then run `/leave`.

---

## 2. Screenshot Checklist (Save in `docs/wireshark/`)

- [x] `tcp_three_way_handshake.png` — Captured on `Adapter for loopback traffic capture` (`tcp.port == 5002`). Shows:
  - **Three-way handshake (`193134`–`193136`)**: `61839 → 5002 [SYN] Seq=0 Win=65535 MSS=65495 WS=256 SACK_PERM`, `5002 → 61839 [SYN, ACK] Seq=0 Ack=1`, `61839 → 5002 [ACK] Seq=1 Ack=1`.
  - **Message exchange**: Frame `196382` (`[PSH, ACK]`, `Len=16`) carries `MSG|Alice|hello\n`, acknowledged by `196383` (`Ack=17`). Frame `283569` from Bob (`Len=11`) is acknowledged by `283572` (`Ack=12`).
  - *(Note: screenshot was taken while capture was still running, before `/leave` teardown `[FIN, ACK]`.)*

![TCP Three-Way Handshake Capture](tcp_three_way_handshake.png)

---

## 3. Packet-Level Explanation (Ready for Report)

- **Three-Way Handshake (`[SYN]` → `[SYN, ACK]` → `[ACK]`):**
  1. When Alice executes `/chat Bob`, `ChatManager.open_chat()` calls `sock.connect(("...", 5002))`. The OS sends a TCP segment with flags `[SYN]`, `Seq=0` (relative), an ephemeral source port, destination port `5002`, initial Window size, and TCP options such as **MSS** (Maximum Segment Size, e.g., `1460` bytes on Ethernet) and **Window Scale** (`WS`).
  2. Bob's listening socket (`ChatManager.server_sock` in `listen(16)`) replies with `[SYN, ACK]`, `Seq=0`, `Ack=1` (acknowledging Alice's SYN consumes 1 sequence number) and advertises Bob's MSS and Window Scale.
  3. Alice completes the handshake with `[ACK]`, `Seq=1`, `Ack=1`, moving both endpoints to `ESTABLISHED` before any application bytes are transmitted.
- **Application Data (`[PSH, ACK]`):**
  - Sending `Hello Bob` transmits `MSG|Alice|Hello Bob\n` (`20` bytes) in a `[PSH, ACK]` segment (`Len=20`). `Ack` advances by the exact payload length (`1 → 21`) on the peer's `[ACK]` response, proving reliable byte-stream delivery.
  - Because `ChatManager` caches open connections in `conns`, switching chats (`/chat Charlie` then `/chat Bob`) reuses the existing `ESTABLISHED` TCP socket without repeating the 3-way handshake.
- **Graceful Teardown vs. Abrupt Crash:**
  - Running `/leave` or `/quit` sends `BYE|Alice\n` (`[PSH, ACK]`) followed by `sock.shutdown(SHUT_RDWR)` / `close()`, producing `[FIN, ACK]` and `[ACK]` segments that cleanly end `_recv_loop()` on the peer.
  - If a peer process crashes unexpectedly without `BYE`, the OS sends `[RST, ACK]` or EOF on the socket, which `_recv_loop()` catches as `EOFError` / `OSError` and reports as `<peer> disconnected.`.
