"""Giao diện console không chặn nhập liệu khi các luồng nền in thông báo."""

import sys
import threading

from prompt_toolkit import PromptSession
from prompt_toolkit.patch_stdout import patch_stdout


class ConsoleUI:
    def __init__(self, prompt="> ", session=None):
        self.prompt = prompt
        self.lock = threading.Lock()  # Khóa màn hình để hai luồng không in đè lên nhau
        self.session = session
        self.running = False

    def show_message(self, text):
        with self.lock:
            print(text, flush=True)

    def show_system(self, msg):
        self.show_message(f"[*] {msg}")

    def show_chat(self, sender, msg):
        self.show_message(f"[{sender}] {msg}")

    def show_error(self, msg):
        self.show_message(f"[!] {msg}")

    def show_progress(self, filename, percent, done=False):
        suffix = "  Done." if done else ""
        self.show_system(f"Sending {filename} ... {percent}%{suffix}")

    def _get_session(self):
        """Chỉ tạo PromptSession khi đang chạy trong terminal thật (tránh lỗi pipe/test)."""
        if self.session is not None:
            return self.session
        try:
            if sys.stdin and sys.stdout and sys.stdin.isatty() and sys.stdout.isatty():
                self.session = PromptSession()
                return self.session
        except Exception:
            return None
        return None

    def _handle_line(self, text, on_input):
        text = text.strip()
        if not text:
            return True
        try:
            return on_input(text) is not False
        except Exception as exc:
            self.show_error(f"Error: {exc}")
            return True

    def run_loop(self, on_input):
        """Đọc lệnh người dùng; patch_stdout giữ nguyên dòng đang gõ khi có tin nhắn tới."""
        self.running = True
        session = self._get_session()
        try:
            if session is not None:
                with patch_stdout():
                    while self.running:
                        try:
                            text = session.prompt(self.prompt)
                        except (KeyboardInterrupt, EOFError):
                            break
                        if not self._handle_line(text, on_input):
                            break
            else:
                while self.running:
                    if sys.stdout and sys.stdout.isatty():
                        with self.lock:
                            sys.stdout.write(self.prompt)
                            sys.stdout.flush()
                    line = sys.stdin.readline()
                    if line == "":
                        break
                    if not self._handle_line(line, on_input):
                        break
        except (KeyboardInterrupt, EOFError):
            pass
        finally:
            self.running = False

    def stop(self):
        self.running = False
