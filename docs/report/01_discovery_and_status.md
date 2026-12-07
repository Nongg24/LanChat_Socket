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
1. **`_listen_sock` (`udp-listen` thread)**: sets `SO_REUSEADDR = 1` (and `SO_REUSEPORT = 1` if available) **before** `bind(("", 9999))`, enabling multiple instances on a single PC to share UDP port `9999`. A `1.0 s` socket timeout ensures `listen_loop()` periodically checks `stop_event` and runs `PeerTable.remove_expired()`.
2. **`_send_sock` (shared by `udp-bcast` and `/status`)**: protected by `self._lock` with `SO_BROADCAST = 1`.

When receiving a packet, `_handle_packet()` validates UTF-8 decoding and `parse_hello()`, silently ignoring malformed datagrams, and ignores self-broadcasts (`username == self.name and tcp_port == self.tcp_port`).

## 1.4 Thread-Safe Peer Directory & Notices (`src/peers.py`)

`PeerTable` stores active peers in a dictionary keyed by lowercase username protected by `threading.Lock()`:
- **Online / status / offline notices**: New peers trigger `"[*] <name> (<ip>) is now online"`, status changes emit `"[*] <name> is now <status>"`, and peers silent for `>= 10.0 s` trigger `"[*] <name> (<ip>) went offline"`.
- **Deadlock avoidance**: `PeerTable` computes notice strings inside `self._lock` and invokes `ConsoleUI.show_system()` **after releasing `self._lock`**, eliminating lock-ordering deadlocks with `ConsoleUI._lock`.
- **Consistent `/list` and `/chat <number>` resolution**: `list_peers()` sorts peers alphabetically and snapshots `_last_order`, ensuring `/chat 2` targets the second entry displayed by the most recent `/list`.

## 1.5 Error Handling & Local Testing

- **Offline / No-LAN Fallback**: If broadcasting to `255.255.255.255` raises `OSError` (e.g., `ENETUNREACH` when disconnected from Wi-Fi/LAN), `send_presence()` automatically falls back to `127.255.255.255` and notifies the user once.
- **Bind & Firewall Diagnostics**: Bind failures surface an explicit message mentioning port conflicts (`SO_REUSEADDR`) and Windows Defender Firewall permissions.
- **Windows UDP Reset Quirk**: `listen_loop()` catches `ConnectionResetError` (`WinError 10054`) so ICMP Port Unreachable events never terminate discovery.
