# Report Section 1 — Peer Discovery & Online Status (UDP)

**Owner:** Nguyễn Văn Hoàng Long (Student ID: 25120095)

## 1.1 Protocol Choice & Design Rationale

LanChat uses **UDP (`SOCK_DGRAM`)** for peer discovery and presence updates because:
- Peers do not know each other's IP addresses in advance; a single broadcast datagram to `255.255.255.255:9999` reaches every active LanChat instance on the local subnet without connection setup overhead.
- Presence state is ephemeral and idempotent: losing an occasional datagram does not corrupt application state because each peer re-announces itself every `3.0` seconds (`BROADCAST_INTERVAL`) and is only marked offline after `10.0` seconds (`PEER_TIMEOUT`) without a heartbeat (tolerating up to three consecutive lost packets).

## 1.2 Wire Format (`HELLO`)

Every 3 seconds—and immediately whenever `/status <online|away>` changes—`DiscoveryManager` encodes and broadcasts a UTF-8 datagram:

```text
HELLO|<username>|<tcp_port>|<status>
```

Example:

```text
HELLO|Quan|5000|online
HELLO|Minh|5001|away
```

- `<username>`: non-empty display name without `|`, CR, or LF.
- `<tcp_port>`: integer in `[1, 65535]` where the peer's TCP chat/file server listens.
- `<status>`: required field, either `online` or `away` (case-insensitive on receipt, normalized to lowercase).

## 1.3 Threading & Socket Configuration

`DiscoveryManager` (`src/discovery.py`) creates two UDP sockets in `__init__` so bind errors fail fast at startup:
1. **`listen_sock` (`listen_loop` thread)**: sets `SO_REUSEADDR = 1` (and `SO_REUSEPORT = 1` if available) **before** `bind(("", 9999))`, enabling multiple instances on a single PC to share UDP port `9999`. A `1.0 s` socket timeout ensures `listen_loop()` periodically checks `stop_event` and runs `PeerTable.remove_expired()`.
2. **`send_sock` (shared by `broadcast_loop` and `/status`)**: protected by `self.lock` with `SO_BROADCAST = 1`, sending to `(self.bcast_addr, self.udp_port)` (defaults to `255.255.255.255`, or `--bcast 127.255.255.255` for offline testing).

When receiving a packet, `_handle_packet()` validates UTF-8 decoding and `parse_hello()`, silently ignoring malformed datagrams, and ignores self-broadcasts (`username == self.name and tcp_port == self.tcp_port`).

## 1.4 Thread-Safe Peer Directory & Notices (`src/peers.py`)

`PeerTable` stores active peers in `self.peers` keyed by lowercase username protected by `self.lock`:
- **Online / status / offline notices**: New peers trigger `"[*] <name> (<ip>) is now online"`, status changes emit `"[*] <name> is now <status>"`, and peers silent for `>= 10.0 s` trigger `"[*] <name> (<ip>) went offline"`.
- **Deadlock avoidance**: `PeerTable` computes notice strings inside `self.lock` and invokes `ConsoleUI.show_system()` **after releasing `self.lock`**, eliminating lock-ordering deadlocks with `ConsoleUI.lock`.
- **Consistent `/list` and `/chat <number>` resolution**: `list_peers()` sorts peers alphabetically and snapshots `self.last_order`, ensuring `/chat 2` targets the second entry displayed by the most recent `/list`.

## 1.5 Error Handling & Local Testing

- **Offline / Loopback Testing**: Pass `--bcast 127.255.255.255` when testing multiple instances on a PC without an active LAN/Wi-Fi network.
- **Bind Failures**: Binding `listen_sock` inside `__init__` immediately surfaces `OSError` at startup if UDP port `9999` cannot be bound.
- **Windows UDP Reset Quirk**: `listen_loop()` catches `ConnectionResetError` (`WinError 10054`) so ICMP Port Unreachable events never terminate discovery.
