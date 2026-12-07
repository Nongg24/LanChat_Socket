# Live Demo Script — Văn Hoàng Long Sections

**Owner:** Nguyễn Văn Hoàng Long (Student ID: 25120095)  
**Total estimated time for Văn Hoàng Long:** ~4 minutes (part of the 10-minute group demo).

## Pre-Demo Preparation

1. Allow Python through Windows Defender Firewall on Private/Public networks.
2. Prepare a sample file in the working directory (e.g., a 2–5 MB PDF or binary file `demo_slides.pdf`) so progress increments (`10% ... 100%`) are clearly visible.
3. Open two terminals (or two laptops on the same LAN/Wi-Fi):
   - Machine/Terminal 1 (`Quan`): `python lanchat.py --name Quan --port 5001`
   - Machine/Terminal 2 (`Minh`): `python lanchat.py --name Minh --port 5002`
   *(If offline on a single laptop, add `--bcast 127.255.255.255` or verify automatic fallback.)*

---

## Part A — Peer Discovery, `/list`, `/status`, and Timeout (~2 min)

1. **Startup & Automatic Discovery**:
   - Start `Quan` first, then start `Minh` 2 seconds later.
   - Point out `[*] Listening on TCP port ...`, `[*] Broadcasting presence on UDP port 9999`, and the automatic `[*] Minh (...) is now online` notice within 3 seconds.
2. **Listing Online Peers**:
   - On `Quan`, run `/list` to show numbered entries with IP and `online` status.
3. **Status Propagation (`/status`)**:
   - On `Minh`, run `/status away`.
   - Immediately run `/list` on `Quan` and highlight the `[*] Minh is now away` notice and updated status column.
   - Switch back with `/status online` on `Minh`.
4. **Timeout Expiration (10 s)**:
   - Close `Minh` (via `/quit` or `Ctrl+C`).
   - Wait 10 seconds on `Quan` and show `[*] Minh (...) went offline` appearing automatically, followed by `/list` showing no peers.
   - Restart `Minh` so both peers are ready for chat and file transfer.

---

## Part B — File Transfer While Chatting (~2 min)

1. **Connect Chat**:
   - On `Quan`, run `/chat Minh` (or `/chat 1`).
   - Exchange one quick line (`Hello Minh, sending slides now`).
2. **Send File & Chat Concurrently**:
   - On `Quan`, run `/send demo_slides.pdf`.
   - Immediately type and send 1–2 chat messages (`Did you get that?`, `Check page 3`) while the progress updates (`10%`, `20%`, ..., `100%  Done.`) print above the input line without blocking typing.
3. **Verify Integrity**:
   - Show on `Minh`'s terminal: `[*] Received 'demo_slides.pdf' (...) from Quan -> downloads\demo_slides.pdf`.
   - Point out that `downloads/` holds the exact file size (and optionally send the same filename a second time to show `demo_slides (1).pdf` collision safety).
