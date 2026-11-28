# LanChat_Socket
LAN chat and file sharing using TCP and UDP sockets (Socket Programming project)

Sheat: https://docs.google.com/spreadsheets/d/1IUAqrbKoEsvIc_ZtWqKxLuW6w0Uj1RhQaFVPZI3UtnI/edit?gid=2068491698#gid=2068491698

# UI API

Do **not** call `print()` directly from network/background threads (UDP listener, TCP receiver, file sender), or it will break the user's input line. Accept a `ui` object (`ConsoleUI`) and call these thread-safe methods instead:

| Method | Output Format | When to use |
| --- | --- | --- |
| `ui.show_message(text)` | `<text>` | Raw multi-line text (e.g. `/list` output) |
| `ui.show_system(msg)` | `[*] <msg>` | Online/offline notices, connection status, unread alerts |
| `ui.show_chat(sender, msg)` | `[<sender>] <msg>` | Incoming/outgoing chat messages |
| `ui.show_error(msg)` | `[!] <msg>` | Network errors, invalid file, disconnect notices |
| `ui.show_progress(filename, percent, done=False)` | `[*] Sending <file> ... <percent>% [Done.]` | File transfer progress (call at intervals like 25/50/75/100% |

### Quick Usage Example

```python
from ui import ConsoleUI

ui = ConsoleUI()

def handle_input(text: str) -> bool:
    if text == "/quit":
        return False
    ui.show_chat("Me", text)
    return True

# Any background thread can safely call:
# ui.show_system("Minh is now online")
# ui.show_chat("Minh", "Hello!")

ui.run_loop(handle_input)

```
