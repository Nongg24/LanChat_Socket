# Report Section 3 — TCP Chat & Protocol (`[TODO - VL]`)

**Owner:** VL

## 3.1 Application-Layer Protocol & Framing

`[TODO - VL: Explain why TCP is a byte stream, how protocol.py builds/parses HELLO, MSG, FILE, and BYE, and how recv_exact() / recv_line() prevent partial reads and message concatenation issues.]`

## 3.2 Multi-Peer TCP Chat Architecture (`src/chat.py`)

`[TODO - VL: Document the TCP acceptor thread (tcp-accept), per-connection receiver threads, active chat switching (/chat <name|number>, /leave), per-peer message histories, and unread notification counters.]`

## 3.3 Error Handling

`[TODO - VL: Document handling of peer crashes/abrupt disconnects, connecting to offline peers, socket timeouts, and malformed TCP payloads.]`
