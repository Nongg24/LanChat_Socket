# Full 10-Minute Group Demo Script & Rehearsal Runbook

**Project:** LanChat_Socket (LAN Chat & File Sharing using TCP and UDP Sockets)  
**Team Members:**
- **Nguyễn Văn Hoàng Long** (`25120095`) — UDP Discovery & File Transfer
- **Nguyễn Việt Long** (`25120096`) — Protocol Framing & Multi-Peer TCP Chat
- **Tạ Tấn Long** (`25120097`) — Console UI, Integration, Testing & Report  

**Target Duration:** 10 minutes (including 1-minute buffer for Q&A / transitions)

---

## 1. Pre-Demo Checklist (Complete 10 Minutes Before Presentation)

- [ ] **Two laptops on the same LAN/Wi-Fi** (preferred) **OR** 3 PowerShell terminals on one laptop (`--port 5001/5002/5003` + `--bcast 127.255.255.255` as instant offline backup).
- [ ] **Windows Defender Firewall:** Python is allowed on Private and Public networks for **UDP port `9999`** and **TCP ports `5000–5005`**.
- [ ] **Dependencies & tests verified:** `pip install -r requirements.txt` installed; `python -m pytest -v` passes all automated tests beforehand.
- [ ] **Demo payload ready:** A 3–5 MB sample file (e.g., `demo_slides.pdf`) in the working directory so file transfer progress (`10% ... 100%  Done.`) is clearly visible during the live demo.
- [ ] **Clean `downloads/` folder:** Remove old test files from `downloads/` before starting so received files and `(1)` collision copies appear cleanly.
- [ ] **Wireshark ready (optional quick glance):** Pre-opened with `udp.port == 9999 || tcp.port == 5002` or ready screenshot artifacts in `docs/wireshark/`.

---

## 2. Minute-by-Minute Timeline (10:00 Total)

| Time | Duration | Speaker | Topic & Live Actions | Source Script |
| --- | --- | --- | --- | --- |
| **0:00 – 1:00** | 1.0 min | **Tấn Long** | **Intro & Architecture:** State project goal (P2P LAN Chat, no central server), why **UDP** (`9999`) is used for discovery/status and **TCP** (`--port`) for chat/file transfer, and launch 3 terminals (`Alice :5001`, `Bob :5002`, `Charlie :5003`). | — |
| **1:00 – 3:00** | 2.0 min | **Văn Hoàng Long** | **UDP Discovery, `/list`, `/status`, Timeout:** Show automatic `[*] ... is now online` within 3 s; run `/list`; run `/status away` & `/status online` on `Bob`; exit `Charlie` and wait 10 s for `went offline` timeout, then restart `Charlie`. | [demo_script_vhl.md](demo_script_vhl.md) (Part A) |
| **3:00 – 5:30** | 2.5 min | **Việt Long** | **Multi-Peer TCP Chat, Unread & `/leave`:** On `Bob`, run `/list` and `/chat 1` (`Alice`), exchange messages containing `|` and UTF-8; have `Charlie` message `Bob` to trigger `(1 unread)` / `(2 unread)`; switch `/chat Charlie` to show unread reset & history replay; run `/leave` (`BYE`); show `/chat UnknownUser` error handling. | [demo_script_vl.md](demo_script_vl.md) (Parts A–C) |
| **5:30 – 7:15** | 1.75 min | **Tấn Long** | **Console UI (Typing While Receiving) & Dispatcher:** On `Alice`, type half a sentence **without Enter** while `Bob` sends 2 chat lines and toggles `/status away`; show `prompt_toolkit` + `patch_stdout()` redraws `> <typed text>` intact; complete the message & send; show `/help`, `/status busy`, and `--name "a\|b"` validation. | [demo_script_tl.md](demo_script_tl.md) (Parts A–B) |
| **7:15 – 9:00** | 1.75 min | **Văn Hoàng Long** | **Concurrent TCP File Transfer & Collision Safety:** On `Alice`, run `/send "demo_slides.pdf"` and immediately send 2 chat messages while `10% .. 100%  Done.` prints without blocking chat; verify `downloads/demo_slides.pdf` on `Bob`; send again to show `demo_slides (1).pdf`; test `/send missing.pdf` error handling. | [demo_script_vhl.md](demo_script_vhl.md) (Part B) |
| **9:00 – 10:00** | 1.0 min | **Tấn Long** | **Graceful Shutdown & Wrap-Up:** Exit `Bob` via `/quit` (showing `BYE` notice on `Alice` and `[*] Bye!`), then exit `Alice` and `Charlie` via `Ctrl+C` (no traceback). Mention 60/60 automated `pytest` checks and invite Q&A. | [demo_script_tl.md](demo_script_tl.md) (Part C) |

---

## 3. Rehearsal & Contingency Notes

1. **If campus/conference Wi-Fi blocks UDP broadcast (`255.255.255.255`):**
   - Switch immediately to `--bcast 127.255.255.255` with 3 terminals on one laptop (`--port 5001/5002/5003`), or connect two laptops via a personal mobile hotspot where peer-to-peer broadcast is permitted.
2. **If `Ctrl+C` is pressed inside `prompt_toolkit`:**
   - `PromptSession.prompt()` raises `KeyboardInterrupt`, caught cleanly by `ConsoleUI.run_loop()` and `lanchat.py`, triggering `stop_event.set()` and `safe_shutdown()`.
3. **Quick Q&A Talking Points:**
   - *Why 1-byte `recv_line()` for TCP headers?* Because `FILE|<sender>|<name>|<size>\n` is followed immediately by raw binary bytes; `recv(4096)` would over-read payload bytes into the header buffer.
   - *Why separate TCP sockets for chat and file transfer?* So a 100 MB file transfer runs in its own `file-send-*` thread without stalling interactive chat messages on the chat socket.
   - *How are race conditions/deadlocks prevented?* Every shared structure (`PeerTable`, `ChatManager`, `DiscoveryManager`, `FileTransferManager`, `ConsoleUI`) uses its own `threading.Lock()`, and managers always release their lock before calling `ConsoleUI` or blocking socket I/O.
