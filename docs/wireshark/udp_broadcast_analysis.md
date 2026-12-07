# Wireshark Analysis — UDP Broadcast Discovery (Văn Hoàng Long)

**Owner:** Nguyễn Văn Hoàng Long (Student ID: 25120095)

## 1. Capture Setup

1. Start Wireshark before launching LanChat.
2. Select the capture interface:
   - **Two or more computers on LAN/Wi-Fi**: select your active **Wi-Fi** or **Ethernet** adapter.
   - **Multiple instances on one PC (offline/loopback)**: select **Adapter for loopback traffic capture** (`Npcap Loopback Adapter`) and launch instances with `--bcast 127.255.255.255` (or let `DiscoveryManager` auto-fallback when offline).
3. Apply the display filter:
   ```text
   udp.port == 9999
   ```
4. Start two instances:
   ```powershell
   python lanchat.py --name Alice --port 5001
   python lanchat.py --name Bob --port 5002
   ```
5. Inside Alice's console, run `/status away` after ~6 seconds so both `online` and `away` packets appear in the capture.

---

## 2. Screenshot Checklist (Save in `docs/wireshark/`)

- [ ] `udp_broadcast_hello.png` — Packet list showing `HELLO|Alice|5001|online` every ~3.0 seconds alongside `HELLO|Alice|5001|away` after `/status away`, plus the Packet Details / Packet Bytes pane showing:
  - **Ethernet II**: Destination `ff:ff:ff:ff:ff:ff` (Broadcast) on LAN (or Loopback header locally)
  - **IPv4**: Destination `255.255.255.255` (Limited Broadcast) or `127.255.255.255`
  - **UDP**: Source Port (ephemeral), Destination Port `9999`, Length = `8 + payload_len`
  - **Data (Payload)**: UTF-8 text `HELLO|Alice|5001|online`

---

## 3. Packet-Level Explanation (Ready for Report)

- **Why UDP Broadcast?** Discovery announces presence to every host on the local subnet in a single datagram without needing prior knowledge of peer IP addresses or maintaining $N(N-1)/2$ TCP connections. Losing an occasional datagram is acceptable because peers re-broadcast every `3.0` seconds and expire only after `10.0` seconds (more than 3 missed intervals).
- **Packet Timing (`3.0 s` delta):** In Wireshark's Time column (`Time since previous displayed packet`), consecutive packets from the same source IP and ephemeral UDP port appear approximately every `3.000` seconds, confirming `stop_event.wait(BROADCAST_INTERVAL)` cadence.
- **Immediate Status Propagation:** When the user runs `/status away`, `DiscoveryManager.set_status("away")` triggers `send_presence()` immediately rather than waiting for the remaining 3-second timer, producing an out-of-cycle `HELLO|Alice|5001|away` datagram visible in the capture.
- **Port Sharing on One Machine:** Both local instances bind UDP `0.0.0.0:9999` using `SO_REUSEADDR` (and `SO_REUSEPORT` on BSD/macOS), so the OS delivers each broadcast datagram to every listening LanChat process on the host; each receiver filters out its own packet when `username == self.name and tcp_port == self.tcp_port`.
