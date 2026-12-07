# Live Demo Script — Tấn Long Sections (Console UI, Integration & Shutdown)

**Owner:** Tạ Tấn Long (Student ID: 25120097)  
**Total estimated time for Tấn Long:** ~3 minutes (part of the 10-minute group demo).

## Pre-Demo Setup

1. Ensure `prompt_toolkit` is installed (`pip install -r requirements.txt`).
2. Start at least two instances in separate Windows Terminal / PowerShell windows (either across 2 LAN PCs or locally with `--port 5001` / `--port 5002`):
   ```powershell
   python lanchat.py --name Quan --port 5001
   python lanchat.py --name Minh --port 5002
   ```
   *(Add `--bcast 127.255.255.255` if testing offline without LAN/Wi-Fi.)*
3. Have a ~3–5 MB sample file (`demo_slides.pdf`) ready on Quan's machine so progress output overlaps with typing.

---

## Part A — Typing While Messages & Notices Arrive (~1.5 min)

1. **Establish chat:** On **Quan**, run `/chat Minh` (or `/chat 1`).
2. **Half-typed input test (`U-01`):**
   - On **Quan**, type `Toi dang go do` and **do NOT press Enter**.
   - While Quan's cursor stays at the end of `> Toi dang go do`, have **Minh** send two chat messages (`Quan oi xong slide chua?`, `Gui qua nha`) and toggle `/status away` -> `/status online`.
   - **Point out to the grader:** `patch_stdout()` + `ConsoleUI._lock` inserts `[Minh] ...` and `[*] Minh is now away` **above** the input line and redraws `> Toi dang go do` intact at the bottom without losing a single character.
   - Finish typing ` ne` and press **Enter** -> `[Quan] Toi dang go do ne` sends cleanly and arrives on Minh.
3. **Typing during file transfer progress (`U-02`):**
   - Start `/send "demo_slides.pdf"` on **Quan** (highlighting quote stripping on Windows paths), and immediately type a half-typed sentence while `10% .. 100%  Done.` progress lines print above the prompt.

---

## Part B — Command Dispatcher & Error Guard (~0.75 min)

1. **Help & invalid commands (`U-03`):**
   - Run `/help` to show all 8 commands cleanly aligned.
   - Run an unknown command (`/ping`) and an invalid status (`/status busy`) -> show concise error messages without crashing.
2. **CLI validation (`U-04`):**
   - Briefly show in a third terminal that `python lanchat.py --name "bad|name"` is rejected by `parse_args()` before binding sockets.

---

## Part C — Graceful Shutdown on `/quit` and `Ctrl+C` (~0.75 min)

1. **`/quit` shutdown (`U-05`):**
   - On **Minh**, run `/quit`.
   - Show **Minh** prints `[*] Bye!` and exits with code `0`, while **Quan** immediately prints `[*] Minh left the chat.` (`BYE|Minh` sent during `ChatManager.shutdown()`).
2. **`Ctrl+C` shutdown (`U-05`):**
   - On **Quan**, press `Ctrl+C`.
   - Show `lanchat.py` catches `KeyboardInterrupt`, stops `ConsoleUI`, sets `stop_event`, closes UDP/TCP sockets cleanly, and prints `[*] Bye!` with no traceback.
