# Report Section 4 — Console UI, Integration & Compilation (`[TODO - TL]`)

**Owner:** TL

## 4.1 Non-Blocking Console UI (`src/ui.py`)

`[TODO - TL: Explain how prompt_toolkit + patch_stdout() keeps the user's input line intact at the bottom while background threads print incoming chat messages, discovery notices, and file progress via ConsoleUI._lock.]`

## 4.2 Command Routing & Application Lifecycle (`src/commands.py`, `lanchat.py`)

`[TODO - TL: Document CommandDispatcher, CLI flags (--name, --port, --bcast), startup thread wiring, global exception guard, and graceful shutdown on /quit or Ctrl+C.]`

## 4.3 Final Report Compilation Checklist (5–10 Pages)

- [ ] Merge Introduction & Overview (`[TODO - TL]`)
- [ ] Merge Architecture & Master Thread Table (`docs/ARCHITECTURE.md`)
- [ ] Merge Protocol Specification (`docs/PROTOCOL.md`)
- [ ] Include Section 1: Discovery & Status (`docs/report/01_discovery_and_status.md` — VHL)
- [ ] Include Section 2: File Transfer (`docs/report/02_file_transfer.md` — VHL)
- [ ] Include Section 3: TCP Chat & Protocol (`docs/report/03_tcp_chat_and_protocol.md` — VL)
- [ ] Include Section 4: Console UI & Integration (`docs/report/04_console_ui_and_integration.md` — TL)
- [ ] Include Wireshark Screenshots & Explanations (`docs/wireshark/`)
- [ ] Include Problems & Solutions (`docs/problems_log.md`) and Test Results (`docs/TEST_REPORT.md`)
