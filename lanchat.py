"""Điểm khởi chạy chính của LanChat: đọc tham số, bật 3 luồng nền và chạy giao diện."""

import argparse
import threading

from src.chat import ChatManager
from src.commands import CommandDispatcher
from src.config import DEFAULT_BROADCAST_ADDR, DEFAULT_TCP_PORT, DEFAULT_UDP_PORT
from src.discovery import DiscoveryManager
from src.ui import ConsoleUI


def parse_args():
    parser = argparse.ArgumentParser(description="LAN Chat & File Sharing")
    parser.add_argument("--name", required=True, help="Display name")
    parser.add_argument("--port", type=int, default=DEFAULT_TCP_PORT, help="TCP listen port")
    parser.add_argument("--bcast", default=DEFAULT_BROADCAST_ADDR, help="UDP broadcast address")
    args = parser.parse_args()

    args.name = args.name.strip()
    if not args.name or any(c in args.name for c in ("|", "\r", "\n")):
        parser.error("--name must be non-empty and cannot contain '|', CR, or LF")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    return args


def main():
    args = parse_args()
    ui = ConsoleUI()
    stop_event = threading.Event()
    discovery = None
    chat = None

    try:
        # Mở socket UDP và TCP ngay khi khởi tạo để báo lỗi sớm nếu trùng port
        discovery = DiscoveryManager(args.name, args.port, args.bcast, ui, stop_event)
        chat = ChatManager(args.name, args.port, discovery, ui, stop_event)
        dispatcher = CommandDispatcher(ui, discovery, chat)

        ui.show_system(f"Listening on TCP port {args.port}")
        ui.show_system(f"Broadcasting presence on UDP port {DEFAULT_UDP_PORT}")

        # Chạy 3 luồng nền: phát UDP HELLO, nghe UDP HELLO, nhận kết nối TCP
        for target in (discovery.broadcast_loop, discovery.listen_loop, chat.accept_loop):
            threading.Thread(target=target, daemon=True).start()

        # Luồng chính (Main) đọc lệnh bàn phím cho tới khi /quit hoặc Ctrl+C
        ui.run_loop(dispatcher.dispatch)
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        ui.show_error(f"Error: {exc}")
    finally:
        ui.stop()
        stop_event.set()
        if chat:
            chat.shutdown()
        if discovery:
            discovery.shutdown()
        ui.show_system("Bye!")


if __name__ == "__main__":
    main()
