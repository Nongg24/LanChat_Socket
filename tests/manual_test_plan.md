# Manual Test Plan

## 0. Setup & Environment Matrix

| Mode | Command / Configuration | Network / Firewall Notes |
| --- | --- | --- |
| **Multiple instances on 1 PC (LAN/Wi-Fi)** | `python lanchat.py --name Alice --port 5001`<br>`python lanchat.py --name Bob --port 5002`<br>`python lanchat.py --name Charlie --port 5003` | Distinct `--name` and `--port` per terminal; all share UDP `9999` via `SO_REUSEADDR`. |
| **Multiple instances on 1 PC (Offline)** | Same as above with `--bcast 127.255.255.255` (or automatic fallback) | Broadcasts over loopback `127.255.255.255:9999` without an active Wi-Fi/LAN gateway. |
| **2+ computers on same LAN/Wi-Fi** | `python lanchat.py --name Quan` (PC 1)<br>`python lanchat.py --name Minh` (PC 2) | Allow Python through Windows Defender Firewall (`UDP 9999` + `TCP 5000`) on Private/Public profiles. |

## 1. Peer Discovery & Online Status (Văn Hoàng Long)

| ID | Scenario | Steps | Expected Result |
| --- | --- | --- | --- |
| D-01 | Multiple instances on one PC | Start 3 instances with `--port 5001`, `5002`, `5003` (use `--bcast 127.255.255.255` if offline). | All 3 bind UDP `9999` without error; each sees the other 2 in `/list` and ignores its own broadcasts. |
| D-02 | Two+ computers on same LAN/Wi-Fi | Start instances on Machine A and Machine B (Windows Firewall allows Python). | Within 3 s, each machine prints `[*] <peer> (<ip>) is now online` and `/list` displays remote LAN IP. |
| D-03 | Status change (`/status`) | Run `/status away` on Peer B, then `/list` on Peer A; switch back with `/status online`. | Peer A immediately prints `[*] B is now away` and `/list` updates the status column. |
| D-04 | Peer timeout (10 s) | Kill or `/quit` Peer B; wait 10 s on Peer A. | Peer A prints `[*] B (<ip>) went offline` and removes B from `/list`. |
| D-05 | Malformed UDP datagram | Send `GARBAGE\|123` to UDP port `9999` via `nc -u` or Python. | Listener ignores packet silently without crashing. |

## 2. File Transfer (Văn Hoàng Long)

| ID | Scenario | Steps | Expected Result |
| --- | --- | --- | --- |
| F-01 | Small & large file integrity | `/chat` a peer and `/send` a small `.txt` and a multi-MB `.pdf`/`.bin`. | Progress prints `10% ... 100%  Done.`; receiver saves in `downloads/` with identical SHA-256 hash. |
| F-02 | Concurrent chat during transfer | Run `/send <large_file>` and type 3 chat messages immediately while transfer runs. | Chat messages send and arrive normally without waiting for transfer completion. |
| F-03 | Filename collision | Send `slides.pdf` twice to the same peer. | Saved as `downloads/slides.pdf` and `downloads/slides (1).pdf` without overwriting. |
| F-04 | Missing file error | Run `/send nonexistent.pdf`. | Prints `[!] File not found: ...`; app stays running. |
| F-05 | Interrupted transfer cleanup | Close receiver or kill sender mid-transfer on a large file. | Receiver deletes partial file from `downloads/` and prints an error notice. |

## 3. TCP Chat & Multi-Peer Switching (Việt Long)

| ID | Scenario | Steps | Expected Result |
| --- | --- | --- | --- |
| C-01 | Bidirectional chat | Start Alice & Bob, run `/list` on Alice, `/chat 1` (or `/chat Bob`), exchange messages with `\|` and UTF-8 text from both terminals, then run `/leave`. | Messages arrive immediately on both sides; `/leave` sends `BYE` and displays `[*] Alice left the chat.` on Bob. |
| C-02 | Unread notifications & switch | Bob runs `/chat Alice`, then Charlie runs `/chat Bob` and sends 2 messages; Bob then runs `/chat Charlie` and later `/chat Alice`. | Bob sees `(1 unread)` and `(2 unread)` notices without mixing Charlie's text into Alice's view; `/chat Charlie` resets unread and replays history. |
| C-03 | Peer disconnect / offline connect | Run `/chat UnknownUser` and `/chat` to a closed/killed peer mid-conversation; send invalid `BROKEN\|x` over TCP (`nc`). | Displays clean error/disconnect notice and keeps the prompt responsive without crashing. |

## 4. Console UI & Integration (Tấn Long)

| ID | Scenario | Steps | Expected Result |
| --- | --- | --- | --- |
| U-01 | Typing while chat messages & discovery notices arrive | Open Alice & Bob; Alice runs `/chat Bob`, types `hello my fri` **without pressing Enter** while Bob sends 2 messages and Charlie joins/changes `/status away`. | Incoming `[Bob] ...` and `[*] Charlie ...` lines appear above `> hello my fri`; finishing `end` + Enter sends the intact `"hello my friend"`. |
| U-02 | Typing while file transfer progress updates arrive | During a multi-MB `/send` transfer, type half a message on the sender console without pressing Enter while `10% .. 100%  Done.` updates print. | Progress updates appear cleanly above the prompt without breaking or losing typed characters. |
| U-03 | Command dispatcher & invalid input handling | Run `/help`, `/status busy`, `/chat` (no arg), `/send` (no arg), `/send "path with spaces.txt"`, `/unknown`, and plain text before `/chat`. | `/help` prints all 8 commands; invalid/missing args print usage/error hints; quoted `/send` strips quotes; app stays responsive without crashing. |
| U-04 | CLI validation & fail-fast port conflict | Launch `python lanchat.py --name "a\|b"`, `--port 0`, `--bcast bad`, and a second instance reusing `--port 5001`. | CLI parser rejects invalid flags before startup; duplicate TCP port fails fast with `[!] Network startup failed ...` and exit code `1`. |
| U-05 | Graceful shutdown (`/quit` & `Ctrl+C`) | Exit one peer with `/quit` and another with `Ctrl+C` while an active chat is open. | Peer receives `BYE` notice (`<name> left the chat.`), `stop_event` stops background threads, sockets close cleanly, and console prints `[*] Bye!`. |
| U-06 | Full end-to-end integration (1 PC & 2+ LAN PCs) | Run full workflow (discovery -> `/list` -> `/status` -> `/chat` -> unread switch -> `/send` + concurrent chat -> `/leave` -> `/quit`) across 3 terminals on 1 PC and across 2+ LAN machines. | All features interoperate cleanly without deadlocks, garbled lines, or unhandled exceptions. |
