# LanChat_Socket

Peer-to-peer LAN chat and file-sharing command-line application built with Python native **UDP** and **TCP** sockets (Socket Programming project).

- **UDP (`9999`)**: Automatic peer discovery (`HELLO` broadcast every 3 s), online/away status updates, and 10 s timeout expiration.
- **TCP (`5000` default)**: Reliable multi-peer chat (`MSG`, `BYE`), unread counters & history replay on view switch, and non-blocking binary file transfer (`FILE`) saved to `downloads/`.
- **Console UI**: `prompt_toolkit` (`PromptSession` + `patch_stdout()`) with a mutex output lock keeps your half-typed input line intact while messages, notices, and file progress arrive concurrently.

## Team Members

| Full Name | Student ID | Responsibilities |
| --- | --- | --- |
| **Nguyễn Văn Hoàng Long** | `25120095` | UDP Peer Discovery & Online Status (`src/discovery.py`, `src/peers.py`, `src/config.py`), TCP File Transfer (`src/filetransfer.py`), UDP Wireshark Analysis |
| **Nguyễn Việt Long** | `25120096` | Application-Layer Protocol & Stream Framing (`src/protocol.py`), Multi-Peer TCP Chat (`src/chat.py`), TCP Wireshark Analysis |
| **Tạ Tấn Long** | `25120097` | Console UI (`src/ui.py`), Command Dispatcher (`src/commands.py`), Entry Point & Integration (`lanchat.py`), Test Plan & Report Compilation |

---

## Project Layout

```text
LanChat_Socket/
├── lanchat.py                  # CLI entry point, worker thread startup, graceful shutdown
├── requirements.txt            # Runtime dependency (prompt_toolkit>=3.0.0)
├── src/
│   ├── config.py               # Shared ports, timeouts, chunk size, and buffer constants
│   ├── protocol.py             # Pipe-delimited builders/parsers + recv_line / recv_exact
│   ├── peers.py                # Thread-safe PeerTable with expiry and /list numbering
│   ├── discovery.py            # UDP broadcast/listen loops & 127.255.255.255 offline fallback
│   ├── filetransfer.py         # Threaded TCP file sender/receiver with collision & partial cleanup
│   ├── chat.py                 # Multi-peer TCP chat manager, histories, and unread counters
│   ├── commands.py             # Slash-command router (/list, /chat, /send, /leave, /status, ...)
│   └── ui.py                   # Thread-safe ConsoleUI (PromptSession + patch_stdout + fallback)
├── tests/
│   ├── test_protocol.py        # Protocol framing & exact stream read tests
│   ├── test_discovery.py       # PeerTable & UDP discovery tests
│   ├── test_filetransfer.py    # TCP file transfer, integrity, collision & cleanup tests
│   ├── test_chat.py            # Multi-peer TCP chat, unread & error handling tests
│   ├── test_ui_and_commands.py # ConsoleUI, CommandDispatcher & lanchat.py tests
│   └── manual_test_plan.md     # Manual end-to-end test scenarios (D-01..U-06)
└── docs/
    ├── ARCHITECTURE.md         # System overview, master thread model & module architecture
    ├── PROTOCOL.md             # Wire-format specification (HELLO, MSG, FILE, BYE)
    ├── TEST_REPORT.md          # Automated pytest & manual integration test results
    ├── problems_log.md         # Problems encountered and solutions across all modules
    ├── wireshark/              # UDP broadcast & TCP 3-way handshake capture guides
    └── report/                 # Individual report sections, compiled FINAL_REPORT.md & demo scripts
```

---

## Requirements & Installation

- **Python:** 3.10+ (tested on Python 3.14.2)
- **Install runtime dependency:**

```powershell
pip install -r requirements.txt
```

- *(Optional, to run the automated test suite)*:

```powershell
pip install pytest
```

---

## CLI Options

| Flag | Default | Description |
| --- | --- | --- |
| `--name` | *(required)* | Display name shown to peers (cannot be empty or contain `\|`, CR, or LF) |
| `--port` | `5000` | TCP listening port (`1..65535`) for incoming chat and file connections |
| `--bcast` | `255.255.255.255` | UDP broadcast IPv4 address (automatically falls back to `127.255.255.255` if offline) |

---

## Running the Application

### 1. Multiple instances on one machine (LAN or offline)

Open separate terminals with distinct `--name` and `--port` values (all instances share UDP port `9999` via `SO_REUSEADDR`):

```powershell
python lanchat.py --name Quan --port 5001
python lanchat.py --name Minh --port 5002
python lanchat.py --name Lan  --port 5003
```

If your computer has no active LAN/Wi-Fi connection, pass `--bcast 127.255.255.255` (or let `DiscoveryManager` fall back automatically on the first failed broadcast):

```powershell
python lanchat.py --name Quan --port 5001 --bcast 127.255.255.255
```

### 2. Across 2+ computers on the same LAN/Wi-Fi

1. Ensure all machines are on the same local network/subnet.
2. **Windows:** Allow Python through **Windows Defender Firewall** (Private and/or Public network) so **UDP port `9999`** and **TCP port `5000`** (or your custom `--port`) are not blocked.
3. **Linux / macOS:** Allow inbound/outbound **UDP `9999`** and **TCP `5000`** if a host firewall is active (e.g., `sudo ufw allow 9999/udp; sudo ufw allow 5000/tcp`). Note that some Linux/macOS terminal emulators require `SO_REUSEPORT` (already handled in `src/discovery.py`) when running multiple local instances.
4. Run on each computer:

```powershell
python lanchat.py --name Quan
```

---

## Available Commands

| Command | Description |
| --- | --- |
| `/list` | Show online users (`number`, `name`, `IP`, `status`) |
| `/chat <name\|number>` | Open or switch to a TCP chat session with an online peer |
| `<any text>` | Send a chat message to the current chat partner |
| `/send <file>` | Send a file to the current chat partner in a background thread (quotes stripped automatically; received files saved in `downloads/`) |
| `/leave` | Close the current chat (`BYE` sent to partner) |
| `/status <online\|away>` | Change your presence status (broadcast immediately via UDP) |
| `/help` | Show all available commands |
| `/quit` | Gracefully close all sessions, threads, and sockets, and exit |

### Example Session

```text
$ python lanchat.py --name Quan --port 5001
[*] Listening on TCP port 5001
[*] Broadcasting presence on UDP port 9999
[*] Minh (192.168.1.12) is now online
> /list
  1. Minh  (192.168.1.12)  online
> /chat 1
[*] Connected to Minh (192.168.1.12:5002)
> Hi Minh, ready for the demo?
[Quan] Hi Minh, ready for the demo?
[Minh] Yes! Send me the slides.
> /send "slides.pdf"
[*] Sending slides.pdf (640.0 KB) ... 10%
[*] Sending slides.pdf (640.0 KB) ... 20%
...
[*] Sending slides.pdf (640.0 KB) ... 100%  Done.
> /quit
[*] Bye!
```

On Minh's console, incoming files are saved automatically into `downloads/`:

```text
[*] Received 'slides.pdf' (640.0 KB) from Quan -> downloads\slides.pdf
```

---

## Running Tests

Run the full automated unit and localhost integration suite (`pytest`):

```powershell
python -m pytest -v
```

For manual multi-instance and multi-machine test steps, see [tests/manual_test_plan.md](tests/manual_test_plan.md).

---

## Documentation & Submission Deliverables

- **Architecture & Thread Model:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **Wire Protocol Specification:** [docs/PROTOCOL.md](docs/PROTOCOL.md)
- **Test Report:** [docs/TEST_REPORT.md](docs/TEST_REPORT.md)
- **Problems & Solutions Log:** [docs/problems_log.md](docs/problems_log.md)
- **Compiled Final Report:** [docs/report/FINAL_REPORT.md](docs/report/FINAL_REPORT.md)
- **Wireshark Capture Guides:** [docs/wireshark/udp_broadcast_analysis.md](docs/wireshark/udp_broadcast_analysis.md), [docs/wireshark/tcp_handshake_analysis.md](docs/wireshark/tcp_handshake_analysis.md)
- **10-Minute Group Demo Script:** [docs/report/demo_script_full.md](docs/report/demo_script_full.md)
