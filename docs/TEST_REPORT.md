# LanChat Test Report

## 1. Automated Test Suite (`pytest`)

Automated unit and localhost integration tests cover the protocol primitives, UDP discovery, peer table, TCP file transfer, multi-peer TCP chat, console UI, command dispatcher, and entry-point lifecycle.

- **Command:** `python -m pytest -v`
- **Environment:** Windows (Python 3.14.2, pytest 9.2.0)

| Test Module | Owner | Scope Covered | Result |
| --- | --- | --- | --- |
| `tests/test_protocol.py` | VL + VHL fixes | `recv_exact`, `recv_line`, 4-field `HELLO` (with `status`), `MSG` (UTF-8, `\|` preservation, newline rejection), 4-field `FILE`, `BYE`, real socketpair & fragmented chat framing, malformed input rejection | 26 passed |
| `tests/test_discovery.py` | VHL | `PeerTable` locking/expiry/lookup, 3-instance local UDP discovery, `/status away`, malformed packet tolerance, `127.255.255.255` offline fallback, bind error firewall hint | 7 passed |
| `tests/test_filetransfer.py` | VHL | Empty/small/large (3 MB) transfers + SHA-256 verification, progress milestones, concurrent chat + 4 MB transfer, filename collisions, path traversal sanitization, 1-byte fragmented reads, missing file, mid-transfer disconnect partial-file deletion, cancellation, offline peer error | 11 passed |
| `tests/test_chat.py` | VL | Bidirectional chat, `/list` number `/chat` + `/leave`, multi-peer unread counters & history replay on view switch, offline/refused/timeout errors, abrupt disconnect, malformed/oversized framing | 8 passed |
| `tests/test_ui_and_commands.py` | TL | `ConsoleUI` formatting & thread-safe concurrent printing, `PromptSession` + `patch_stdout()` typing while background messages arrive, global exception guard, `EOFError`/`KeyboardInterrupt` exit, all `CommandDispatcher` routes & quoted `/send` paths, `lanchat.py` `parse_args()`, `_run_worker()`, and `safe_shutdown()` | 8 passed |
| **Total** | | | **60 passed (0 failed)** |

---

## 2. End-to-End Integration & Manual Test Results (`TL`)

End-to-end multi-process verification was executed by **TL** on Windows (Python 3.14.2) by spawning 3 live `python lanchat.py` subprocesses (`Alice :5001`, `Bob :5002`, `Charlie :5003`, `--bcast 127.255.255.255`) alongside `PromptSession` + `patch_stdout()` concurrency tests. Physical two-machine LAN rehearsal items are explicitly noted as pending.

| Test ID | Environment | Tester | Status | Notes |
| --- | --- | --- | --- | --- |
| D-01 | Windows, 3 local `lanchat.py` instances (`--port 5001/5002/5003`) | TL | **Passed** | All 3 instances bound UDP `9999`, discovered each other, and displayed peers in `/list`. |
| D-02 | 2+ physical PCs on same LAN/Wi-Fi | — | **Pending 2-PC LAN rehearsal** | Requires two physical machines on the same Wi-Fi/LAN subnet with Windows Firewall allowance. |
| D-03 | Windows, 3 local `lanchat.py` instances | TL | **Passed** | `/status away` and `/status online` propagated immediately to peers (`[*] Bob is now away` / `online`). |
| D-04 | Windows, 3 local `lanchat.py` instances | TL | **Passed** | After `Charlie` exited via `/quit`, `Alice` emitted `[*] Charlie (127.0.0.1) went offline` after ~10 s timeout. |
| D-05 | Windows, live `lanchat.py` + raw UDP `GARBAGE\|123` | TL | **Passed** | Malformed UDP datagram to port `9999` ignored without crashing running processes. |
| F-01 | Windows, live `lanchat.py` (`Alice` -> `Bob`, 2 MB binary file) | TL | **Passed** | Progress reached `100%  Done.`; received `downloads/my demo file.bin` matched source SHA-256. |
| F-02 | Windows, live `lanchat.py` (chat during 2 MB `/send`) | TL | **Passed** | Chat messages sent immediately after `/send` arrived on `Bob` concurrently with file transfer. |
| F-03 | Windows, live `lanchat.py` (duplicate filename `/send`) | TL | **Passed** | Second send saved safely as `downloads/my demo file (1).bin` with matching SHA-256. |
| F-04 | Windows, live `lanchat.py` (`/send nonexistent.pdf`) | TL | **Passed** | Printed `[!] File not found: nonexistent.pdf`; session remained responsive. |
| F-05 | Windows automated integration (`tests/test_filetransfer.py`) | VHL / TL | **Passed (automated)** | Mid-transfer disconnect closed file handle and deleted partial file cleanly (`test_interrupted_transfer_deletes_partial_file`). |
| C-01 | Windows, live `lanchat.py` (`Alice`, `Bob`) | TL | **Passed** | `/chat 1` connected, UTF-8 + `\|` messages delivered bidirectionally, `/leave` sent `BYE` and notified partner. |
| C-02 | Windows, live `lanchat.py` (`Alice`, `Bob`, `Charlie`) | TL | **Passed** | Background messages from `Charlie` incremented `(1 unread)` / `(2 unread)` on `Bob`; `/chat Charlie` replayed history cleanly. |
| C-03 | Windows, live `lanchat.py` + `tests/test_chat.py` | VL / TL | **Passed** | `/chat UnknownUser` displayed clean error; abrupt disconnect & malformed TCP framing verified in `tests/test_chat.py`. |
| U-01 | Windows, `PromptSession` + `create_pipe_input()` + `patch_stdout()` | TL | **Passed (automated)** | Half-typed `"hello "` stayed intact while background `show_chat` + `show_system` printed; `"hello world"` received intact (`tests/test_ui_and_commands.py`). |
| U-02 | Windows, `PromptSession` + `patch_stdout()` + `ConsoleUI._lock` | TL | **Passed (automated)** | Verified concurrent background output via `ConsoleUI._lock` & `patch_stdout()` does not corrupt prompt input. |
| U-03 | Windows, live `lanchat.py` + `tests/test_ui_and_commands.py` | TL | **Passed** | `/help`, unknown command, `/status busy`, chat without active partner, quoted `/send "..."`, and global exception guard all verified. |
| U-04 | Windows, live `lanchat.py` subprocesses | TL | **Passed** | `--name "a\|b"` rejected by `parse_args()` (exit code `2`); occupied TCP port `5099` (`SO_EXCLUSIVEADDRUSE`) failed fast with `[!] Network startup failed` (exit code `1`). |
| U-05 | Windows, live `lanchat.py` + `tests/test_ui_and_commands.py` | TL | **Passed** | `/quit` exited with code `0` and `[*] Bye!`; `KeyboardInterrupt`/`EOFError` exit paths verified in `tests/test_ui_and_commands.py`. |
| U-06 | Windows (3 local instances) / 2+ physical LAN PCs | TL | **Passed (1 PC, 3 instances)** / **Pending 2-PC LAN rehearsal** | Full 3-instance workflow passed end-to-end on Windows; 2-PC physical LAN run pending final team rehearsal. |
