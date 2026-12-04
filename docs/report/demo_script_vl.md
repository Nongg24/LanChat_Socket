# Live Demo Script — VL Sections

**Total estimated time for VL:** ~3 minutes (part of the 10-minute group demo).

## Pre-Demo Setup

Open three terminals on one PC (or across LAN machines) with distinct names and TCP ports:
```powershell
python lanchat.py --name Alice --port 5001
python lanchat.py --name Bob   --port 5002
python lanchat.py --name Charlie --port 5003
```
*(Add `--bcast 127.255.255.255` if testing offline without Wi-Fi/LAN.)*

---

## Part A — Bidirectional Chat, `/chat <number>`, and `/leave` (~1.5 min)

1. **Open chat by `/list` number:**
   - On **Bob**, run `/list` to show `1. Alice` and `2. Charlie`.
   - Run `/chat 1` on **Bob** to open a TCP connection to Alice (`[*] Connected to Alice (...)`).
2. **Exchange messages in both directions:**
   - On **Bob**, type `Hello Alice!`. Show `[Alice] ...` / `[Bob] Hello Alice!` appearing immediately on Alice's console.
   - On **Alice**, run `/chat Bob` and reply `Hi Bob, got your message!`. Point out both terminals displaying the live conversation.

---

## Part B — Multi-Peer Unread Notification & View Switching (~1 min)

1. **Background message triggers unread counter:**
   - While **Bob** is still in `/chat Alice`, switch to **Charlie**'s terminal and run `/chat Bob`, then send two messages: `Hey Bob, quick question` and `Are you free?`.
   - Show **Bob**'s console prints `[*] New message from Charlie (1 unread). Type /chat Charlie to view.` and `(2 unread)` without mixing Charlie's text into Alice's active chat.
2. **Switch view and replay history:**
   - On **Bob**, run `/chat Charlie`.
   - Show that Bob switches cleanly (`[*] Switched to chat with Charlie`), clears the unread counter, and immediately replays Charlie's missed messages (`--- Chat history with Charlie ---`).
   - Run `/leave` on **Bob** to send `BYE|Bob` and show `[*] Bob left the chat.` on Charlie's terminal.

---

## Part C — Error Handling (~0.5 min)

1. **Offline user:** On **Bob**, run `/chat UnknownUser` and show `[!] User 'UnknownUser' is not online.`
2. **Abrupt disconnect:** Close **Alice**'s terminal (`Ctrl+C`) or run `/quit`; show **Bob** receives a clean disconnect/left notice and returns safely to the prompt without crashing.
