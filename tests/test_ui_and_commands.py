"""Kiểm tra ConsoleUI, CommandDispatcher và parse_args trong lanchat.py."""

import io
import sys
import threading
import time

import pytest
from prompt_toolkit import PromptSession
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from prompt_toolkit.output.plain_text import PlainTextOutput

import lanchat
from src.commands import HELP_TEXT, CommandDispatcher
from src.config import DEFAULT_BROADCAST_ADDR, DEFAULT_TCP_PORT
from src.ui import ConsoleUI


class StubUI:
    def __init__(self):
        self.messages = []
        self.errors = []

    def show_message(self, text):
        self.messages.append(text)

    def show_error(self, msg):
        self.errors.append(msg)


class StubDiscovery:
    def __init__(self):
        self.list_calls = 0
        self.statuses = []

    def show_online_users(self):
        self.list_calls += 1

    def set_status(self, status):
        self.statuses.append(status)


class StubChat:
    def __init__(self):
        self.sent = []
        self.opened = []
        self.files = []
        self.leaves = 0

    def send_message(self, text):
        self.sent.append(text)

    def open_chat(self, target):
        self.opened.append(target)

    def send_file(self, path):
        self.files.append(path)

    def leave_chat(self):
        self.leaves += 1


def test_console_ui_formatting_and_thread_safety(capsys):
    ui = ConsoleUI()
    ui.show_system("Ready")
    ui.show_chat("Minh", "Hello")
    ui.show_error("Failed")
    ui.show_progress("a.bin", 100, done=True)

    barrier = threading.Barrier(4)

    def worker(idx):
        barrier.wait()
        for i in range(10):
            ui.show_chat(f"U{idx}", f"m{i}")

    threads = [threading.Thread(target=worker, args=(k,)) for k in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=3.0)

    lines = capsys.readouterr().out.splitlines()
    assert lines[:4] == ["[*] Ready", "[Minh] Hello", "[!] Failed", "[*] Sending a.bin ... 100%  Done."]
    assert len(lines) == 44


def test_prompt_session_typing_while_messages_arrive():
    received = []
    out_buf = io.StringIO()

    with create_pipe_input() as pipe_input:
        output = PlainTextOutput(out_buf)
        with create_app_session(input=pipe_input, output=output):
            ui = ConsoleUI(session=PromptSession(input=pipe_input, output=output))

            def on_input(text):
                received.append(text)
                return text != "/quit"

            def bg():
                pipe_input.send_text("hello ")
                time.sleep(0.05)
                ui.show_chat("Minh", "incoming")
                time.sleep(0.05)
                pipe_input.send_text("world\r")
                time.sleep(0.05)
                pipe_input.send_text("/quit\r")

            t = threading.Thread(target=bg, daemon=True)
            t.start()
            ui.run_loop(on_input)
            t.join(timeout=3.0)

    assert received == ["hello world", "/quit"]
    assert "[Minh] incoming" in out_buf.getvalue()


def test_run_loop_exception_guard_and_eof_exit(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO("\n  boom  \n/quit\n"))
    ui = ConsoleUI()
    seen = []

    def on_input(text):
        seen.append(text)
        if text == "boom":
            raise RuntimeError("boom!")
        return False

    ui.run_loop(on_input)
    assert seen == ["boom", "/quit"]
    assert "[!] Error: boom!" in capsys.readouterr().out
    assert not ui.running

    class FakeSession:
        def __init__(self, exc):
            self.exc = exc

        def prompt(self, _prompt):
            raise self.exc()

    with create_app_session(output=DummyOutput()):
        for exc_type in (EOFError, KeyboardInterrupt):
            s_ui = ConsoleUI(session=FakeSession(exc_type))
            s_ui.run_loop(lambda _t: True)
            assert not s_ui.running


def test_command_dispatcher_routes_all_commands():
    ui, disc, chat = StubUI(), StubDiscovery(), StubChat()
    d = CommandDispatcher(ui, disc, chat)

    assert d.dispatch("   ") is True
    assert d.dispatch("/help") is True and ui.messages[-1] == HELP_TEXT
    assert d.dispatch("/list") is True and disc.list_calls == 1
    assert d.dispatch("/status away") is True and disc.statuses == ["away"]
    assert d.dispatch("/chat") is True and "Usage: /chat" in ui.errors[-1]
    assert d.dispatch("/chat Bob") is True and chat.opened == ["Bob"]
    assert d.dispatch("/send") is True and "Usage: /send" in ui.errors[-1]
    assert d.dispatch('/send "a.txt"') is True and chat.files == ["a.txt"]
    assert d.dispatch("/leave") is True and chat.leaves == 1
    assert d.dispatch("Hi") is True and chat.sent == ["Hi"]
    assert d.dispatch("/nope") is True and "Unknown command" in ui.errors[-1]
    assert d.dispatch("/quit") is False


def test_parse_args_valid_and_invalid(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["lanchat.py", "--name", "  Quan  "])
    args = lanchat.parse_args()
    assert (args.name, args.port, args.bcast) == ("Quan", DEFAULT_TCP_PORT, DEFAULT_BROADCAST_ADDR)

    for bad in (
        ["lanchat.py", "--name", "   "],
        ["lanchat.py", "--name", "a|b"],
        ["lanchat.py", "--name", "a\nb"],
        ["lanchat.py", "--name", "Quan", "--port", "0"],
        ["lanchat.py", "--name", "Quan", "--port", "70000"],
    ):
        monkeypatch.setattr(sys, "argv", bad)
        with pytest.raises(SystemExit):
            lanchat.parse_args()
