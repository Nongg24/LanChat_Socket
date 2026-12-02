# Manual Test Plan

## 1. Peer Discovery & Online Status (`VHL`)

| ID | Scenario | Steps | Expected Result |
| --- | --- | --- | --- |
| D-01 | Multiple instances on one PC | Start 3 instances with `--port 5001`, `5002`, `5003` (use `--bcast 127.255.255.255` if offline). | All 3 bind UDP `9999` without error; each sees the other 2 in `/list` and ignores its own broadcasts. |
| D-02 | Two+ computers on same LAN/Wi-Fi | Start instances on Machine A and Machine B (Windows Firewall allows Python). | Within 3 s, each machine prints `[*] <peer> (<ip>) is now online` and `/list` displays remote LAN IP. |
| D-03 | Status change (`/status`) | Run `/status away` on Peer B, then `/list` on Peer A; switch back with `/status online`. | Peer A immediately prints `[*] B is now away` and `/list` updates the status column. |
| D-04 | Peer timeout (10 s) | Kill or `/quit` Peer B; wait 10 s on Peer A. | Peer A prints `[*] B (<ip>) went offline` and removes B from `/list`. |
| D-05 | Malformed UDP datagram | Send `GARBAGE\|123` to UDP port `9999` via `nc -u` or Python. | Listener ignores packet silently without crashing. |

## 2. File Transfer (`VHL`)

| ID | Scenario | Steps | Expected Result |
| --- | --- | --- | --- |
| F-01 | Small & large file integrity | `/chat` a peer and `/send` a small `.txt` and a multi-MB `.pdf`/`.bin`. | Progress prints `10% ... 100%  Done.`; receiver saves in `downloads/` with identical SHA-256 hash. |
| F-02 | Concurrent chat during transfer | Run `/send <large_file>` and type 3 chat messages immediately while transfer runs. | Chat messages send and arrive normally without waiting for transfer completion. |
| F-03 | Filename collision | Send `slides.pdf` twice to the same peer. | Saved as `downloads/slides.pdf` and `downloads/slides (1).pdf` without overwriting. |
| F-04 | Missing file error | Run `/send nonexistent.pdf`. | Prints `[!] File not found: ...`; app stays running. |
| F-05 | Interrupted transfer cleanup | Close receiver or kill sender mid-transfer on a large file. | Receiver deletes partial file from `downloads/` and prints an error notice. |

## 3. TCP Chat & Multi-Peer Switching (`[TODO - VL]`)

| ID | Scenario | Steps | Expected Result |
| --- | --- | --- | --- |
| C-01 | Bidirectional chat | `[TODO - VL: Open /chat between 2 peers and exchange multi-line messages.]` | Messages appear immediately on both sides. |
| C-02 | Unread notifications & switch | `[TODO - VL: Receive message from Peer C while chatting with Peer B, then switch to Peer C.]` | Shows unread count notice; switching replays unread messages. |
| C-03 | Peer disconnect / offline connect | `[TODO - VL: /chat offline peer or kill partner mid-chat.]` | Displays clean notice and returns to main prompt. |

## 4. Console UI & Integration (`[TODO - TL]`)

| ID | Scenario | Steps | Expected Result |
| --- | --- | --- | --- |
| U-01 | Typing while receiving | `[TODO - TL: Type half a message without pressing Enter while peer sends messages and files.]` | Incoming lines appear above `> <typed text>` without losing typed characters. |
| U-02 | Shutdown (`/quit` & `Ctrl+C`) | `[TODO - TL: Exit cleanly using both /quit and Ctrl+C.]` | All sockets/threads shut down cleanly and prints `[*] Bye!`. |
