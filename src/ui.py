import sys
import threading
from typing import Callable, Optional

from prompt_toolkit import PromptSession
from prompt_toolkit.patch_stdout import patch_stdout


class ConsoleUI:
    """Thread-safe console UI keeping the user prompt intact during background output."""

    def __init__(self, prompt: str = "> ", session: Optional[PromptSession] = None):
        self.prompt = prompt
        self._lock = threading.Lock()
        self._session = session
        self._running = False

    def show_message(self, text: str) -> None:
        # Thread-safe print for all modules
        with self._lock:
            print(text, flush=True)

    def show_system(self, msg: str) -> None:
        self.show_message(f"[*] {msg}")

    def show_chat(self, sender: str, msg: str) -> None:
        self.show_message(f"[{sender}] {msg}")

    def show_error(self, msg: str) -> None:
        self.show_message(f"[!] {msg}")

    def show_progress(self, filename: str, percent: int, done: bool = False) -> None:
        suffix = "  Done." if done else ""
        self.show_system(f"Sending {filename} ... {percent}%{suffix}")

    def _get_session(self) -> Optional[PromptSession]:
        if self._session is not None:
            return self._session
        try:
            if sys.stdin is not None and sys.stdout is not None and sys.stdin.isatty() and sys.stdout.isatty():
                self._session = PromptSession()
                return self._session
        except Exception:
            return None
        return None

    def _handle_line(self, raw_text: str, on_input: Callable[[str], bool]) -> bool:
        text = raw_text.strip()
        if not text:
            return True
        # Global exception guard to prevent crashes from command handlers
        try:
            should_continue = on_input(text)
        except Exception as e:
            self.show_error(f"Error: {e}")
            return True
        return should_continue is not False

    def _read_fallback_line(self) -> str:
        if sys.stdout is not None and sys.stdout.isatty():
            with self._lock:
                sys.stdout.write(self.prompt)
                sys.stdout.flush()
        line = sys.stdin.readline()
        if line == "":
            raise EOFError
        return line

    def run_loop(self, on_input: Callable[[str], bool]) -> None:
        self._running = True
        session = self._get_session()
        try:
            if session is not None:
                with patch_stdout():
                    while self._running:
                        try:
                            text = session.prompt(self.prompt)
                        except (KeyboardInterrupt, EOFError):
                            break
                        if not self._handle_line(text, on_input):
                            break
            else:
                while self._running:
                    try:
                        text = self._read_fallback_line()
                    except (KeyboardInterrupt, EOFError):
                        break
                    if not self._handle_line(text, on_input):
                        break
        finally:
            self._running = False

    def stop(self) -> None:
        self._running = False
