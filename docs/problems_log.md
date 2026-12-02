# Problems Faced and Solutions Log

## 1. Peer Discovery & File Transfer (VHL)

| # | Problem | Root Cause | Solution |
| --- | --- | --- | --- |
| 1 | Multiple instances on one PC failed with `Address already in use` when binding UDP port `9999`. | Default UDP sockets do not allow multiple processes to bind the same port concurrently. | Set `SO_REUSEADDR = 1` (and `SO_REUSEPORT = 1` where available) **before** `bind(("", 9999))` in `DiscoveryManager._bind_listen_socket()`. |
| 2 | `PeerTable` notices (`show_system`) risked deadlocking with `ConsoleUI._lock`. | Calling `ui.show_system()` while holding `PeerTable._lock` creates a lock-order cycle if the UI or another thread touches `PeerTable`. | Compute notice strings inside `self._lock` and invoke `self._ui.show_system()` only **after** releasing `self._lock`. |
| 3 | Sending a `FILE` header followed immediately by binary bytes caused over-read / corrupt file payloads when using buffered line reads or large `recv()`. | TCP has no message boundaries; `recv(4096)` consumes bytes past `\n` into the header buffer. | Added `protocol.recv_line()` reading 1 byte at a time until `\n` so raw file bytes stay intact on the socket, and verified exact length/hash in `tests/test_filetransfer.py`. |
| 4 | Deleting a partial file on Windows after mid-transfer disconnect raised `PermissionError`. | Windows locks open file handles against `unlink()` until the file descriptor is closed. | Always close `fh` in the exception/cleanup handler **before** calling `saved_path.unlink(missing_ok=True)`. |
| 5 | Broadcasting to `255.255.255.255` failed on an offline laptop without a LAN gateway, and Windows raised `WinError 10054` on UDP sockets. | No default route exists offline (`ENETUNREACH`), and Windows turns ICMP Port Unreachable into `ConnectionResetError` on `recvfrom()`. | Added automatic fallback to `127.255.255.255` in `DiscoveryManager.send_presence()` and caught `ConnectionResetError` in `listen_loop()`. |
| 6 | **Fixed (overwritten in `src/protocol.py` & `tests/test_protocol.py`)**: Initial `protocol.py` lacked `<status>` in `HELLO`, included an unused optional `tcp_port` field in `FILE`, and lacked `recv_line()`. | Early draft did not match the assignment brief (`HELLO\|name\|tcp_port\|status`) or TCP binary header framing needs. | Overwrote `src/protocol.py` and `tests/test_protocol.py` cleanly with strict 4-field `HELLO`, 4-field `FILE`, and `recv_line()`, removing unused aliases. |
| 7 | **Fixed (overwritten in `lanchat.py`)**: Entry point imported `commands`, `ui`, and non-existent `mocks` instead of `src.*` modules. | Initial stub was written before `src/` package modules existed. | Updated `lanchat.py` to import `ChatManager`, `CommandDispatcher`, `DiscoveryManager`, `ConsoleUI`, and constants from `src.*`. |

## 2. TCP Chat & Protocol (VL)

`[TODO - VL: Add problems encountered and solutions implemented for chat.py / protocol.py.]`

## 3. Console UI & Integration (TL)

`[TODO - TL: Add problems encountered and solutions implemented for ui.py / commands.py / lanchat.py.]`
