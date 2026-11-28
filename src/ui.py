import threading
from typing import Callable

from prompt_toolkit import PromptSession
from prompt_toolkit.patch_stdout import patch_stdout


class ConsoleUI:
    def __init__(self, prompt: str = "> "):
        self.prompt = prompt
        self._lock = threading.Lock()
        self._session = PromptSession()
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

    def run_loop(self, on_input: Callable[[str], bool]) -> None:
        self._running = True
        with patch_stdout():
            while self._running:
                try:
                    text = self._session.prompt(self.prompt)
                except (KeyboardInterrupt, EOFError):
                    break

                text = text.strip()
                if not text:
                    continue
                # Global exception guard to prevent crashes from command handlers
                try:
                    should_continue = on_input(text)
                except Exception as e:
                    self.show_error(f"Error: {e}")
                    continue

                if should_continue is False:
                    break
        self._running = False
    def stop(self) -> None:
        self._running = False
