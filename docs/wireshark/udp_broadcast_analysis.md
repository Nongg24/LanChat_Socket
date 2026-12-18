# Wireshark Analysis — UDP Broadcast Discovery (Văn Hoàng Long)

**Owner:** Nguyễn Văn Hoàng Long (Student ID: 25120095)

## 1. Capture Setup

1. Start Wireshark before launching LanChat.
2. Select the capture interface:
   - **Two or more computers on LAN/Wi-Fi**: select your active **Wi-Fi** or **Ethernet** adapter.
   - **Multiple instances on one PC (offline/loopback)**: select **Adapter for loopback traffic capture** (`Npcap Loopback Adapter`) and launch instances with `--bcast 127.255.255.255`.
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

- [x] `udp_broadcast_hello.png` — Captured on `Adapter for loopback traffic capture` (`udp.port == 9999`, `--bcast 127.255.255.255`). Frame `367474` shows:
  - **Null/Loopback** (or **Ethernet II** Broadcast `ff:ff:ff:ff:ff:ff` on LAN)
  - **IPv4**: `Src: 127.0.0.1`, `Dst: 127.255.255.255`
  - **UDP**: `Src Port: 52133`, `Dst Port: 9999`, `Len=23` (`Frame: 55 bytes`)
  - **Data (Payload)**: UTF-8 text `HELLO|Alice|5001|online` (23 bytes)
  - **Timing observed**: Alice (`52133`) sent `Len=23` every ~`3.0 s` (`8.770`, `11.777`, `14.780`, `17.788`, `20.790`, `23.801`), then immediately sent a `Len=21` datagram at `24.866` (`~1.07 s` later) on `/status away` (matching `HELLO|Alice|5001|away`), resuming ~`3.0 s` intervals (`26.809`, `29.816`, `32.831`, `35.837`, `38.837`). Bob (`52536`) sent `Len=21` every ~`3.0 s` (matching `HELLO|Bob|5002|online`).

![UDP Broadcast Discovery Capture](udp_broadcast_hello.png)

---

## 3. Packet-Level Explanation (Ready for Report)

- **Why UDP Broadcast?** Discovery announces presence to every host on the local subnet in a single datagram without needing prior knowledge of peer IP addresses or maintaining $N(N-1)/2$ TCP connections. Losing an occasional datagram is acceptable because peers re-broadcast every `3.0` seconds and expire only after `10.0` seconds (more than 3 missed intervals).
- **Packet Timing (`3.0 s` delta):** In Wireshark's Time column (`Time since previous displayed packet`), consecutive packets from the same source IP and ephemeral UDP port appear approximately every `3.000` seconds, confirming `stop_event.wait(BROADCAST_INTERVAL)` cadence.
- **Immediate Status Propagation:** When the user runs `/status away`, `DiscoveryManager.set_status("away")` triggers `send_presence()` immediately rather than waiting for the remaining 3-second timer, producing an out-of-cycle `HELLO|Alice|5001|away` datagram visible in the capture.
- **Port Sharing on One Machine:** Both local instances bind UDP `0.0.0.0:9999` using `SO_REUSEADDR` (and `SO_REUSEPORT` on BSD/macOS), so the OS delivers each broadcast datagram to every listening LanChat process on the host; each receiver filters out its own packet when `username == self.name and tcp_port == self.tcp_port`.
