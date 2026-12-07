# Report Section 4 — Console UI, Integration & Compilation

**Owner:** Tạ Tấn Long (Student ID: 25120097)

## 4.1 Non-Blocking Console UI (`src/ui.py`)

A command-line chat client has only one terminal screen, so incoming chat messages, UDP peer notices (`is now online`, `went offline`, `is now away`), and TCP file transfer progress updates (`10% ... 100%  Done.`) arrive asynchronously from background threads while the user is typing at the `> ` prompt. Calling plain `input()` and `print()` directly across threads corrupts half-typed text and interleaves partial lines.

To solve this, `ConsoleUI` (`src/ui.py`) combines two mechanisms:

1. **Prompt Redrawing (`prompt_toolkit.PromptSession` + `patch_stdout()`):**
   - After comparing `option_a_prompt_toolkit.py` and `option_b_manual_redraw.py` (raw key-by-key `msvcrt.getwch()` / `termios` with `\r\033[K` ANSI redraw), the team chose `prompt_toolkit` (`PromptSession` inside `with patch_stdout():`) for cross-platform editing support (arrow keys, Unicode/Vietnamese input, backspace, command history, and terminal resizing).
   - Whenever any background thread prints while `session.prompt("> ")` is active, `patch_stdout()` automatically clears the current input line, prints the incoming message above it, and redraws `> <user's buffered input>` cleanly without losing typed characters.
   - `PromptSession` is initialized lazily inside `_get_session()` only when `sys.stdin` and `sys.stdout` are interactive TTYs (and accepts an optional injected `session` for automated tests). In headless or piped environments where no Win32 console screen buffer exists, `run_loop()` automatically falls back to `sys.stdin.readline()`, preventing `NoConsoleScreenBufferError`.

2. **Thread-Safe Output Lock (`ConsoleUI._lock`) & Standardized API:**
   - All modules emit output exclusively through `ConsoleUI` helper methods:
     - `show_message(text)`: raw/list output (`HELP_TEXT`, `/list` table)
     - `show_system(msg)`: `[*] <msg>` (startup banners, peer discovery, unread notices, `Bye!`)
     - `show_chat(sender, msg)`: `[<sender>] <msg>`
     - `show_error(msg)`: `[!] <msg>`
     - `show_progress(filename, percent, done=False)`: `[*] Sending <filename> ... <percent>%` (with `  Done.` at completion)
   - Every print passes through `with self._lock:`, guaranteeing that two threads never interleave characters on the same output line.
   - To avoid lock-order inversion deadlocks, `PeerTable`, `DiscoveryManager`, `ChatManager`, and `FileTransferManager` always release their own locks before calling any `ConsoleUI` method.

## 4.2 Command Routing & Application Lifecycle (`src/commands.py`, `lanchat.py`)

### Command Dispatcher (`src/commands.py`)

`CommandDispatcher.dispatch(text)` separates chat messages from slash commands:

- Any non-empty line **not** starting with `/` is sent to the active chat partner via `ChatManager.send_message(text)`.
- Lines starting with `/` are split (`maxsplit=1`) into a case-insensitive command token and optional argument:
  - `/help` -> prints `HELP_TEXT` listing all 8 commands.
  - `/quit` -> returns `False` to exit `ConsoleUI.run_loop()` and trigger shutdown.
  - `/list` -> calls `DiscoveryManager.show_online_users()`.
  - `/status <online|away>` -> validates the status keyword and updates `DiscoveryManager.set_status()`.
  - `/chat <name|number>` -> verifies a non-empty target and switches/connects via `ChatManager.open_chat()`.
  - `/send <file>` -> strips surrounding `"` or `'` quotes (common when dragging/pasting Windows paths) and delegates to `ChatManager.send_file()`.
  - `/leave` -> calls `ChatManager.leave_chat()`.
  - Unknown commands or missing arguments display concise usage/help messages via `ui.show_error()`.

### Entry Point, Worker Supervision & Graceful Shutdown (`lanchat.py`)

1. **Strict CLI Validation (`parse_args()`):** Parses `--name` (required, non-empty, rejects `|`, `\r`, `\n`), `--port` (default `5000`, valid range `1..65535`), and `--bcast` (default `255.255.255.255`, validated with `ipaddress.IPv4Address`).
2. **Fail-Fast Startup:** `DiscoveryManager` binds UDP `9999` and `ChatManager` binds TCP `--port` inside `__init__` before any worker threads start, catching `OSError` and exiting with status `1` if network initialization fails.
3. **Daemon Worker Threads & Global Exception Guards:** Launches `udp-bcast`, `udp-listen`, and `tcp-accept` wrapped in `_run_worker()`, which catches unexpected exceptions and prints `[!] Worker '<name>' stopped unexpectedly: ...` unless `stop_event` is already set. Similarly, `ConsoleUI._handle_line()` wraps `on_input(text)` in a global `try...except Exception` guard so invalid user actions never crash the REPL.
4. **Graceful Shutdown (`finally:`):** Exiting via `/quit`, `EOFError`, or `Ctrl+C` (`KeyboardInterrupt`) stops the UI loop (`ui.stop()`), signals `stop_event.set()`, invokes `safe_shutdown(chat, ui)` (sending `BYE` and closing TCP sockets) and `safe_shutdown(discovery, ui)` (closing UDP sockets), joins worker threads with a `1.0 s` timeout, and prints `[*] Bye!` on normal exit (`exit_code == 0`).

## 4.3 Final Report Compilation Checklist (5–10 Pages)

- [x] Merge Introduction & Overview (`docs/report/FINAL_REPORT.md`)
- [x] Merge Architecture & Master Thread Table (`docs/ARCHITECTURE.md`)
- [x] Merge Protocol Specification (`docs/PROTOCOL.md`)
- [x] Include Section 1: Discovery & Status (`docs/report/01_discovery_and_status.md` — Văn Hoàng Long)
- [x] Include Section 2: File Transfer (`docs/report/02_file_transfer.md` — Văn Hoàng Long)
- [x] Include Section 3: TCP Chat & Protocol (`docs/report/03_tcp_chat_and_protocol.md` — Việt Long)
- [x] Include Section 4: Console UI & Integration (`docs/report/04_console_ui_and_integration.md` — Tấn Long)
- [x] Include Wireshark Packet Analysis & Screenshot Slots (`docs/wireshark/`)
- [x] Include Problems & Solutions (`docs/problems_log.md`) and Test Results (`docs/TEST_REPORT.md`)
