"""Tests for ConsoleUI, CommandDispatcher, and lanchat.py integration (Tấn Long)."""

from __future__ import annotations

import io
import sys
import threading
import time
from typing import List, Tuple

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
    def __init__(self) -> None:
        self.messages: List[str] = []
        self.system_msgs: List[str] = []
        self.error_msgs: List[str] = []

    def show_message(self, text: str) -> None:
        self.messages.append(text)

    def show_system(self, msg: str) -> None:
        self.system_msgs.append(msg)

    def show_error(self, msg: str) -> None:
        self.error_msgs.append(msg)


class StubDiscovery:
    def __init__(self) -> None:
        self.list_calls = 0
        self.statuses: List[str] = []

    def show_online_users(self) -> None:
        self.list_calls += 1

    def set_status(self, status: str) -> None:
        self.statuses.append(status)


class StubChat:
    def __init__(self) -> None:
        self.sent_messages: List[str] = []
        self.opened_targets: List[str] = []
        self.sent_files: List[str] = []
        self.leave_calls = 0

    def send_message(self, text: str) -> None:
        self.sent_messages.append(text)

    def open_chat(self, target: str) -> None:
        self.opened_targets.append(target)

    def send_file(self, filepath: str) -> None:
        self.sent_files.append(filepath)

    def leave_chat(self) -> None:
        self.leave_calls += 1


def test_console_ui_formatting(capsys):
    ui = ConsoleUI()
    ui.show_message("plain line")
    ui.show_system("Listening on TCP port 5000")
    ui.show_chat("Minh", "Hello Quan")
    ui.show_error("File not found")
    ui.show_progress("slides.pdf (2.0 MB)", 50, done=False)
    ui.show_progress("slides.pdf (2.0 MB)", 100, done=True)

    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        "plain line",
        "[*] Listening on TCP port 5000",
        "[Minh] Hello Quan",
        "[!] File not found",
        "[*] Sending slides.pdf (2.0 MB) ... 50%",
        "[*] Sending slides.pdf (2.0 MB) ... 100%  Done.",
    ]


def test_console_ui_thread_safe_concurrent_printing(capsys):
    ui = ConsoleUI()
    num_threads = 8
    per_thread = 25
    barrier = threading.Barrier(num_threads)

    def worker(tid: int) -> None:
        barrier.wait()
        for i in range(per_thread):
            ui.show_chat(f"User{tid}", f"msg-{tid}-{i}")

    threads = [threading.Thread(target=worker, args=(t,)) for t in range(num_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5.0)

    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == num_threads * per_thread
    for t in range(num_threads):
        for i in range(per_thread):
            assert f"[User{t}] msg-{t}-{i}" in lines


def test_prompt_session_typing_while_messages_arrive():
    received: List[str] = []
    half_typed = threading.Event()
    bg_printed = threading.Event()
    out_buf = io.StringIO()

    with create_pipe_input() as pipe_input:
        output = PlainTextOutput(out_buf)
        with create_app_session(input=pipe_input, output=output):
            session = PromptSession(input=pipe_input, output=output)
            ui = ConsoleUI(session=session)

            def on_input(text: str) -> bool:
                received.append(text)
                return text != "/quit"

            def background_sender() -> None:
                pipe_input.send_text("hello ")
                half_typed.set()
                time.sleep(0.05)
                ui.show_chat("Minh", "incoming")
                ui.show_system("notice")
                bg_printed.set()
                time.sleep(0.05)
                pipe_input.send_text("world\r")
                time.sleep(0.05)
                pipe_input.send_text("/quit\r")

            t = threading.Thread(target=background_sender, daemon=True)
            t.start()
            ui.run_loop(on_input)
            t.join(timeout=5.0)

    assert half_typed.is_set()
    assert bg_printed.is_set()
    assert received == ["hello world", "/quit"]
    rendered = out_buf.getvalue()
    assert "[Minh] incoming" in rendered
    assert "[*] notice" in rendered


def test_run_loop_global_exception_guard_and_quit(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO("\n  boom  \n/quit\n"))
    ui = ConsoleUI()
    calls: List[str] = []

    def on_input(text: str) -> bool:
        calls.append(text)
        if text == "boom":
            raise RuntimeError("handler failed")
        return False

    ui.run_loop(on_input)
    out = capsys.readouterr().out
    assert calls == ["boom", "/quit"]
    assert "[!] Error: handler failed" in out


def test_run_loop_exits_on_eof_and_keyboard_interrupt(monkeypatch):
    class FakeSession:
        def __init__(self, exc_factory):
            self._exc_factory = exc_factory

        def prompt(self, _prompt: str) -> str:
            raise self._exc_factory()

    with create_app_session(output=DummyOutput()):
        for exc_type in (EOFError, KeyboardInterrupt):
            ui = ConsoleUI(session=FakeSession(exc_type))
            called = False

            def on_input(_text: str) -> bool:
                nonlocal called
                called = True
                return True

            ui.run_loop(on_input)
            assert not called
            assert not ui._running

    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    fallback_ui = ConsoleUI()
    fallback_ui.run_loop(lambda _t: True)
    assert not fallback_ui._running


def test_command_dispatcher_routes_all_commands():
    ui = StubUI()
    discovery = StubDiscovery()
    chat = StubChat()
    dispatcher = CommandDispatcher(ui, discovery, chat)

    assert dispatcher.dispatch("   ") is True
    assert dispatcher.dispatch("/help") is True
    assert ui.messages[-1] == HELP_TEXT

    assert dispatcher.dispatch("/list") is True
    assert discovery.list_calls == 1

    assert dispatcher.dispatch("/status ONLINE") is True
    assert dispatcher.dispatch("/status away") is True
    assert discovery.statuses == ["online", "away"]

    assert dispatcher.dispatch("/status busy") is True
    assert "Usage: /status <online|away>" in ui.error_msgs[-1]

    assert dispatcher.dispatch("/chat") is True
    assert "Usage: /chat <name|number>" in ui.error_msgs[-1]
    assert dispatcher.dispatch("/chat Bob") is True
    assert chat.opened_targets == ["Bob"]

    assert dispatcher.dispatch("/send") is True
    assert "Usage: /send <file>" in ui.error_msgs[-1]
    assert dispatcher.dispatch("/send file.txt") is True
    assert dispatcher.dispatch('/send "C:\\my folder\\file.txt"') is True
    assert dispatcher.dispatch("/send 'file.txt'") is True
    assert chat.sent_files == ["file.txt", "C:\\my folder\\file.txt", "file.txt"]

    assert dispatcher.dispatch("/leave") is True
    assert chat.leave_calls == 1

    assert dispatcher.dispatch("Hello there") is True
    assert chat.sent_messages == ["Hello there"]

    assert dispatcher.dispatch("/unknown arg") is True
    assert "Unknown command '/unknown'" in ui.error_msgs[-1]

    assert dispatcher.dispatch("/quit") is False


def test_parse_args_valid_and_invalid(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["lanchat.py", "--name", "  Quan  "])
    args = lanchat.parse_args()
    assert args.name == "Quan"
    assert args.port == DEFAULT_TCP_PORT
    assert args.bcast == DEFAULT_BROADCAST_ADDR

    monkeypatch.setattr(
        sys, "argv", ["lanchat.py", "--name", "Minh", "--port", "5002", "--bcast", "127.255.255.255"]
    )
    args = lanchat.parse_args()
    assert (args.name, args.port, args.bcast) == ("Minh", 5002, "127.255.255.255")

    bad_argvs = [
        ["lanchat.py", "--name", "   "],
        ["lanchat.py", "--name", "bad|name"],
        ["lanchat.py", "--name", "bad\nname"],
        ["lanchat.py", "--name", "Quan", "--port", "0"],
        ["lanchat.py", "--name", "Quan", "--port", "70000"],
        ["lanchat.py", "--name", "Quan", "--bcast", "not-an-ip"],
    ]
    for argv in bad_argvs:
        monkeypatch.setattr(sys, "argv", argv)
        with pytest.raises(SystemExit):
            lanchat.parse_args()


def test_run_worker_and_safe_shutdown():
    ui = StubUI()
    stop_event = threading.Event()

    def failing_worker() -> None:
        raise RuntimeError("socket broke")

    lanchat._run_worker("udp-listen", failing_worker, ui, stop_event)
    assert len(ui.error_msgs) == 1
    assert "Worker 'udp-listen' stopped unexpectedly: socket broke" in ui.error_msgs[0]

    stop_event.set()
    lanchat._run_worker("udp-listen", failing_worker, ui, stop_event)
    assert len(ui.error_msgs) == 1

    lanchat.safe_shutdown(None, ui)

    class BrokenComponent:
        def shutdown(self) -> None:
            raise OSError("close failed")

    lanchat.safe_shutdown(BrokenComponent(), ui)
    assert "Shutdown warning: close failed" in ui.error_msgs[-1]
