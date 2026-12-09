# Problems Faced and Solutions Log

## 1. Peer Discovery & File Transfer (Văn Hoàng Long)

| # | Problem | Root Cause | Solution |
| --- | --- | --- | --- |
| 1 | Multiple instances on one PC failed with `Address already in use` when binding UDP port `9999`. | Default UDP sockets do not allow multiple processes to bind the same port concurrently. | Set `SO_REUSEADDR = 1` (and `SO_REUSEPORT = 1` where available) **before** `bind(("", 9999))` in `DiscoveryManager.__init__()`. |
| 2 | `PeerTable` notices (`show_system`) risked deadlocking with `ConsoleUI.lock`. | Calling `ui.show_system()` while holding `PeerTable.lock` creates a lock-order cycle if the UI or another thread touches `PeerTable`. | Compute notice strings inside `self.lock` and invoke `self.ui.show_system()` only **after** releasing `self.lock`. |
| 3 | Sending a `FILE` header followed immediately by binary bytes caused over-read / corrupt file payloads when using buffered line reads or large `recv()`. | TCP has no message boundaries; `recv(4096)` consumes bytes past `\n` into the header buffer. | Added `protocol.recv_line()` reading 1 byte at a time until `\n` so raw file bytes stay intact on the socket, then `recv_exact()` reads exact chunks. |
| 4 | Deleting a partial file on Windows after mid-transfer disconnect raised `PermissionError`. | Windows locks open file handles against `os.remove()` until the file descriptor is closed. | Open the file inside `with open(save_path, "wb") as f:` so the handle closes automatically before `os.remove(save_path)` runs in `except`. |
| 5 | Windows raised `WinError 10054` (`ConnectionResetError`) on UDP sockets, and offline PCs without a LAN route cannot reach `255.255.255.255`. | Windows turns ICMP Port Unreachable into `ConnectionResetError` on `recvfrom()`, and offline tests use loopback broadcast. | Caught `ConnectionResetError` in `listen_loop()` and supported `--bcast 127.255.255.255` via CLI flag. |
| 6 | **Fixed (in `src/protocol.py` & `tests/test_protocol.py`)**: Initial `protocol.py` lacked `<status>` in `HELLO`, included an unused optional `tcp_port` field in `FILE`, and lacked `recv_line()`. | Early draft did not match the assignment brief (`HELLO\|name\|tcp_port\|status`) or TCP binary header framing needs. | Rewrote `src/protocol.py` and `tests/test_protocol.py` cleanly with strict 4-field `HELLO`, 4-field `FILE`, and `recv_line()`. |
| 7 | **Fixed (in `lanchat.py`)**: Entry point imported `commands`, `ui`, and non-existent `mocks` instead of `src.*` modules. | Initial stub was written before `src/` package modules existed. | Updated `lanchat.py` to import `ChatManager`, `CommandDispatcher`, `DiscoveryManager`, `ConsoleUI`, and constants from `src.*`. |

## 2. TCP Chat & Protocol (Việt Long)

| # | Problem | Root Cause | Solution |
| --- | --- | --- | --- |
| 1 | Switching `/chat` between peers tore down the previous TCP socket, losing incoming background messages. | Scaffolded `open_chat()` closed the old socket on switch instead of keeping connections open per peer. | Cached active TCP sockets per peer in `ChatManager.conns` alongside `histories` and `unread`, keeping background chats alive. |
| 2 | Blocked `recv()` threads could stall `shutdown()` or `leave_chat()` on Linux/macOS. | Closing a socket from another thread does not always wake a thread blocked inside `recv()` without `shutdown(SHUT_RDWR)`. | Added `_close_sock()` calling `sock.shutdown(socket.SHUT_RDWR)` before `sock.close()`. |
| 3 | Sending a message containing `\n` or `\r` risked dropping a healthy TCP chat connection. | Building the `MSG` wire line inside the same `try` block as `sendall()` triggered `_remove_conn()` on `ValueError`. | Validated `build_msg()` before `sendall()` so invalid local input shows an error without closing the socket. |
| 4 | Calling `ConsoleUI` output methods while holding `ChatManager.lock` could deadlock with UI threads. | Lock-order inversion between `ChatManager.lock` and `ConsoleUI.lock`. | Snapshot state under `self.lock` and release it before invoking `self.ui.*` or blocking socket calls. |

## 3. Console UI & Integration (Tấn Long)

| # | Problem | Root Cause | Solution |
| --- | --- | --- | --- |
| 1 | Background thread output (`MSG`, discovery notices, file progress) broke and overwrote half-typed user input in the terminal. | Standard `input()` blocks and shares `stdout` without knowing what the user has typed on the current line. | Adopted `prompt_toolkit.PromptSession` inside `with patch_stdout():` in `src/ui.py`, automatically erasing and redrawing `> <typed text>` above incoming lines. |
| 2 | Concurrent prints from `listen_loop`, `tcp-recv-*`, `file-send-*`, and `Main` risked interleaved or garbled console lines. | Multiple threads writing directly to `sys.stdout` without synchronization can split lines mid-output. | Centralized all output behind `ConsoleUI` (`show_message`, `show_system`, `show_chat`, `show_error`, `show_progress`) protected by `ConsoleUI.lock`. |
| 3 | Pasted or dragged Windows file paths wrapped in quotes (e.g., `/send "C:\My Docs\slides.pdf"`) failed `os.path.isfile()`. | `split(maxsplit=1)` preserved literal leading/trailing `"` or `'` characters in the path argument. | Added `arg.strip("\"'")` in `CommandDispatcher.dispatch()` for `/send` before forwarding the path to `ChatManager.send_file()`. |
| 4 | Port conflicts at startup, malformed CLI flags, or unexpected exceptions in command handlers could crash the app or leave sockets open. | Unvalidated CLI arguments or uncaught exceptions bypass cleanup and leave sockets hanging. | Validated `--name` and `--port` in `parse_args()`, bound sockets inside `__init__` to fail fast, added a global exception guard in `ConsoleUI._handle_line()`, and closed `chat`/`discovery` inside `lanchat.py`'s `finally:` block. |
| 5 | Eagerly creating `PromptSession()` in `ConsoleUI.__init__` raised `NoConsoleScreenBufferError` in non-Win32-console environments (Git Bash/mintty, piped stdin, `pytest`). | `prompt_toolkit`'s `Win32Output` queries `GetConsoleScreenBufferInfo` at `PromptSession()` instantiation time, failing when stdout/stdin is not a Win32 console. | Made `PromptSession` initialization lazy inside `_get_session()` (only when `isatty()` holds, with an optional injectable `session` parameter) and added a `sys.stdin.readline()` fallback in `run_loop()`. |
