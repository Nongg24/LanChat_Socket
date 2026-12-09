"""Bộ điều phối lệnh (Command Dispatcher): nhận lệnh gõ từ UI và gọi hàm tương ứng."""

HELP_TEXT = """Available commands:
  /list                   Show online users
  /chat <name|number>     Open a chat with the selected user
  <any text>              Send a message to the current chat partner
  /send <file>            Send a file to the current chat partner
  /leave                  Close the current chat
  /status <online|away>   Change your online status
  /help                   Show all commands
  /quit                   Exit the program"""


class CommandDispatcher:
    def __init__(self, ui, discovery, chat):
        self.ui = ui
        self.discovery = discovery
        self.chat = chat

    def dispatch(self, text):
        text = text.strip()
        if not text:
            return True

        # Không bắt đầu bằng '/' -> gửi thành tin nhắn chat
        if not text.startswith("/"):
            self.chat.send_message(text)
            return True

        parts = text.split(maxsplit=1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        # Thêm lệnh mới (/...) ngay tại chuỗi if/elif dưới đây
        if cmd == "/help":
            self.ui.show_message(HELP_TEXT)
        elif cmd == "/quit":
            return False
        elif cmd == "/list":
            self.discovery.show_online_users()
        elif cmd == "/status":
            self.discovery.set_status(arg)
        elif cmd == "/chat":
            if not arg:
                self.ui.show_error("Usage: /chat <name|number>")
            else:
                self.chat.open_chat(arg)
        elif cmd == "/send":
            arg = arg.strip("\"'")
            if not arg:
                self.ui.show_error("Usage: /send <file>")
            else:
                self.chat.send_file(arg)
        elif cmd == "/leave":
            self.chat.leave_chat()
        else:
            self.ui.show_error(f"Unknown command '{cmd}'. Type /help for available commands.")

        return True
