# LanChat Test Report

## 1. Automated Test Suite (`pytest`)

Automated unit and localhost integration tests cover the protocol primitives, UDP discovery, peer table, TCP file transfer, multi-peer TCP chat, console UI, command dispatcher, and entry-point lifecycle.

- **Command:** `python -m pytest -v`
- **Environment:** Windows (Python 3.14.2, pytest 9.2.0)

| Test Module | Owner | Scope Covered | Result |
| --- | --- | --- | --- |
| `tests/test_protocol.py` | Việt Long | `recv_exact`, `recv_line`, 4-field `HELLO`, `MSG` (UTF-8 & `\|`), `FILE`, `BYE`, malformed input rejection | 8 passed |
| `tests/test_discovery.py` | Văn Hoàng Long | `PeerTable` notices/lookup/timeout, local UDP discovery, `/status away`, malformed & self-packet ignore | 3 passed |
| `tests/test_filetransfer.py` | Văn Hoàng Long | Send/receive file integrity & progress, partial-file deletion on disconnect, concurrent chat + 1 MB transfer, missing file error | 4 passed |
| `tests/test_chat.py` | Việt Long | Bidirectional chat, `/list` number `/chat` + `/leave`, multi-peer unread counters & history replay, offline peer & abrupt disconnect | 4 passed |
| `tests/test_ui_and_commands.py` | Tấn Long | `ConsoleUI` formatting & thread-safe printing, `PromptSession` + `patch_stdout()` typing while messages arrive, global exception guard, `EOFError`/`KeyboardInterrupt` exit, `CommandDispatcher` routes, `parse_args()` | 5 passed |
| **Total** | | | **24 passed (0 failed)** |

---

## 2. End-to-End Integration & Manual Test Results (Tấn Long)

**Team:** Nguyễn Văn Hoàng Long (`25120095`), Nguyễn Việt Long (`25120096`), Tạ Tấn Long (`25120097`)

End-to-end multi-process verification was executed by **Tấn Long** on Windows (Python 3.14.2) by spawning 3 live `python lanchat.py` subprocesses (`Alice :5001`, `Bob :5002`, `Charlie :5003`, `--bcast 127.255.255.255`) alongside `PromptSession` + `patch_stdout()` concurrency tests. Physical two-machine LAN rehearsal items are explicitly noted as pending.

| Test ID | Environment | Tester | Status | Notes |
| --- | --- | --- | --- | --- |
| D-01 | Windows, 3 local `lanchat.py` instances (`--port 5001/5002/5003`) | Tấn Long | **Passed** | All 3 instances bound UDP `9999`, discovered each other, and displayed peers in `/list`. |
| D-02 | 2+ physical PCs on same LAN/Wi-Fi | — | **Pending 2-PC LAN rehearsal** | Requires two physical machines on the same Wi-Fi/LAN subnet with Windows Firewall allowance. |
| D-03 | Windows, 3 local `lanchat.py` instances | Tấn Long | **Passed** | `/status away` and `/status online` propagated immediately to peers (`[*] Bob is now away` / `online`). |
| D-04 | Windows, 3 local `lanchat.py` instances | Tấn Long | **Passed** | After `Charlie` exited via `/quit`, `Alice` emitted `[*] Charlie (127.0.0.1) went offline` after ~10 s timeout. |
| D-05 | Windows, live `lanchat.py` + raw UDP `GARBAGE\|123` | Tấn Long | **Passed** | Malformed UDP datagram to port `9999` ignored without crashing running processes. |
| F-01 | Windows, live `lanchat.py` (`Alice` -> `Bob`, 2 MB binary file) | Tấn Long | **Passed** | Progress reached `100%  Done.`; received `downloads/my demo file.bin` matched source SHA-256. |
| F-02 | Windows, live `lanchat.py` (chat during 2 MB `/send`) | Tấn Long | **Passed** | Chat messages sent immediately after `/send` arrived on `Bob` concurrently with file transfer. |
| F-03 | Windows, live `lanchat.py` (`/send nonexistent.pdf`) | Tấn Long | **Passed** | Printed `[!] File not found: nonexistent.pdf`; session remained responsive. |
| F-04 | Windows automated integration (`tests/test_filetransfer.py`) | Văn Hoàng Long / Tấn Long | **Passed (automated)** | Mid-transfer disconnect closed file handle and deleted partial file cleanly (`test_interrupted_transfer_deletes_partial_file`). |
| C-01 | Windows, live `lanchat.py` (`Alice`, `Bob`) | Tấn Long | **Passed** | `/chat 1` connected, UTF-8 + `\|` messages delivered bidirectionally, `/leave` sent `BYE` and notified partner. |
| C-02 | Windows, live `lanchat.py` (`Alice`, `Bob`, `Charlie`) | Tấn Long | **Passed** | Background messages from `Charlie` incremented `(1 unread)` / `(2 unread)` on `Bob`; `/chat Charlie` replayed history cleanly. |
| C-03 | Windows, live `lanchat.py` + `tests/test_chat.py` | Việt Long / Tấn Long | **Passed** | `/chat UnknownUser` displayed clean error; abrupt disconnect & malformed TCP framing verified in `tests/test_chat.py`. |
| U-01 | Windows, `PromptSession` + `create_pipe_input()` + `patch_stdout()` | Tấn Long | **Passed (automated)** | Half-typed `"hello "` stayed intact while background `show_chat` + `show_system` printed; `"hello world"` received intact (`tests/test_ui_and_commands.py`). |
| U-02 | Windows, `PromptSession` + `patch_stdout()` + `ConsoleUI.lock` | Tấn Long | **Passed (automated)** | Verified concurrent background output via `ConsoleUI.lock` & `patch_stdout()` does not corrupt prompt input. |
| U-03 | Windows, live `lanchat.py` + `tests/test_ui_and_commands.py` | Tấn Long | **Passed** | `/help`, unknown command, chat without active partner, quoted `/send "..."`, and global exception guard all verified. |
| U-04 | Windows, live `lanchat.py` subprocesses | Tấn Long | **Passed** | `--name "a\|b"` and `--port 0` rejected by `parse_args()` (exit code `2`); duplicate TCP port fails fast before starting workers. |
| U-05 | Windows, live `lanchat.py` + `tests/test_ui_and_commands.py` | Tấn Long | **Passed** | `/quit` exited cleanly with `[*] Bye!`; `KeyboardInterrupt`/`EOFError` exit paths verified in `tests/test_ui_and_commands.py`. |
| U-06 | Windows (3 local instances) / 2+ physical LAN PCs | Tấn Long | **Passed (1 PC, 3 instances)** / **Pending 2-PC LAN rehearsal** | Full 3-instance workflow passed end-to-end on Windows; 2-PC physical LAN run pending final team rehearsal. |
