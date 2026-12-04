# LanChat Test Report

## 1. Automated Test Suite (`pytest`)

Automated unit and localhost integration tests cover the protocol primitives, UDP discovery, peer table, and TCP file transfer modules.

- **Command:** `python -m pytest -v`
- **Environment:** Windows (Python 3.14.3, pytest 9.2.0)

| Test Module | Owner | Scope Covered | Result |
| --- | --- | --- | --- |
| `tests/test_protocol.py` | VL + VHL fixes | `recv_exact`, `recv_line`, 4-field `HELLO` (with `status`), `MSG` (UTF-8, `\|` preservation, newline rejection), 4-field `FILE`, `BYE`, real socketpair & fragmented chat framing, malformed input rejection | 26 passed |
| `tests/test_discovery.py` | VHL | `PeerTable` locking/expiry/lookup, 3-instance local UDP discovery, `/status away`, malformed packet tolerance, `127.255.255.255` offline fallback, bind error firewall hint | 7 passed |
| `tests/test_filetransfer.py` | VHL | Empty/small/large (3 MB) transfers + SHA-256 verification, progress milestones, concurrent chat + 4 MB transfer, filename collisions, path traversal sanitization, 1-byte fragmented reads, missing file, mid-transfer disconnect partial-file deletion, cancellation, offline peer error | 11 passed |
| `tests/test_chat.py` | VL | Bidirectional chat, `/list` number `/chat` + `/leave`, multi-peer unread counters & history replay on view switch, offline/refused/timeout errors, abrupt disconnect, malformed/oversized framing | 8 passed |
| **Total** | | | **52 passed (0 failed)** |

---

## 2. End-to-End Manual Integration Results (`[TODO - TL]`)

`[TODO - TL: Run tests/manual_test_plan.md across 2+ LAN machines and multiple local instances after VL completes chat history/unread features, and record Pass/Fail evidence below.]`

| Test ID | Environment | Tester | Status | Notes |
| --- | --- | --- | --- | --- |
| D-01 .. D-05 | `[TODO - TL]` | `[TODO - TL]` | Pending manual run | Automated equivalents pass in `tests/test_discovery.py` |
| F-01 .. F-05 | `[TODO - TL]` | `[TODO - TL]` | Pending manual run | Automated equivalents pass in `tests/test_filetransfer.py` |
| C-01 .. C-03 | `[TODO - TL]` | `[TODO - TL]` | Pending manual run | Automated equivalents pass in `tests/test_chat.py` |
| U-01 .. U-02 | `[TODO - TL]` | `[TODO - TL]` | Pending manual run | |
