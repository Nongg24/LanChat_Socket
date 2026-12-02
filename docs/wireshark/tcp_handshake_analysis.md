# Wireshark Analysis — TCP Three-Way Handshake (`[TODO - VL]`)

**Owner:** VL

## 1. Capture Setup

1. Select the active LAN/Wi-Fi adapter (or `Npcap Loopback Adapter` for local multi-instance testing).
2. Filter by the target peer's TCP listen port (default `5000` or custom `--port`, e.g., `5002`):
   ```text
   tcp.port == 5002
   ```
3. Run `/chat <peer>` from the client instance to initiate the TCP connection.

## 2. Screenshot Checklist (Save in `docs/wireshark/`)

- [ ] `tcp_three_way_handshake.png` — Packet list and Flow Graph showing `[SYN]`, `[SYN, ACK]`, `[ACK]` followed by the first `MSG|...` or `FILE|...` segment and `[FIN, ACK]` on `/leave`.

## 3. Packet-Level Explanation

`[TODO - VL: Explain SEQ/ACK numbers during the 3-way handshake, window scaling/MSS negotiation, and connection teardown when /leave or /quit sends BYE.]`
