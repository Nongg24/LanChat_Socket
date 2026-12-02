# LanChat_Socket
LAN chat and file sharing using TCP and UDP sockets (Socket Programming project).

Sheet: https://docs.google.com/spreadsheets/d/1IUAqrbKoEsvIc_ZtWqKxLuW6w0Uj1RhQaFVPZI3UtnI/edit?gid=2068491698#gid=2068491698

## Requirements & Installation

- Python 3.10+ (tested on Python 3.14)
- Install dependencies:

```powershell
pip install -r requirements.txt
```

## Running the Application

### Multiple instances on one machine (LAN or offline)

Open separate terminals with distinct TCP ports (`--port`) and names (`--name`):

```powershell
python lanchat.py --name Quan --port 5001
python lanchat.py --name Minh --port 5002
python lanchat.py --name Lan  --port 5003
```

If your machine has no active LAN/Wi-Fi network, pass `--bcast 127.255.255.255` (or let `DiscoveryManager` automatically fall back to `127.255.255.255`):

```powershell
python lanchat.py --name Quan --port 5001 --bcast 127.255.255.255
```

### Across 2+ computers on the same LAN/Wi-Fi

1. Allow Python through Windows Defender Firewall on each computer so UDP broadcast packets on port `9999` and TCP connections on `--port` (default `5000`) are permitted.
2. Run on each computer:

```powershell
python lanchat.py --name Quan
```

## Available Commands

| Command | Description |
| --- | --- |
| `/list` | Show online users (`number`, `name`, `IP`, `status`) |
| `/chat <name\|number>` | Open a TCP chat session with an online peer |
| `<any text>` | Send a message to the current chat partner |
| `/send <file>` | Send a file to the current chat partner (non-blocking thread; saved in `downloads/`) |
| `/leave` | Close the current chat |
| `/status <online\|away>` | Change your presence status (broadcast via UDP) |
| `/help` | Show all commands |
| `/quit` | Exit the program |

## Running Tests

```powershell
python -m pytest -v
```

`[TODO - TL: Review/expand README for final submission checklist and add any platform-specific notes for Linux/macOS if tested.]`
