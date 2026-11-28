import argparse
import ipaddress
import sys
import threading

from commands import CommandDispatcher
from ui import ConsoleUI

# Replace with real modules once A and B finish
from mocks import MockDiscovery as DiscoveryManager
from mocks import MockChat as ChatManager

DEFAULT_TCP_PORT = 5000
DEFAULT_UDP_PORT = 9999
DEFAULT_BCAST = "255.255.255.255"


def parse_args():
    parser = argparse.ArgumentParser(description="LAN Chat & File Sharing")
    parser.add_argument("--name", required=True, help="Display name")
    parser.add_argument("--port", type=int, default=DEFAULT_TCP_PORT, help="TCP listen port")
    parser.add_argument("--bcast", default=DEFAULT_BCAST, help="UDP broadcast address")
    args = parser.parse_args()

    name = args.name.strip()
    if not name or any(c in name for c in ("|", "\r", "\n")):
        parser.error("--name must be non-empty and cannot contain '|', CR, or LF")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")

    bcast = args.bcast.strip()
    try:
        ipaddress.IPv4Address(bcast)
    except ValueError:
        parser.error("--bcast must be a valid IPv4 address")

    args.name = name
    args.bcast = bcast
    return args


def _run_worker(name: str, target, ui: ConsoleUI, stop_event: threading.Event) -> None:
    try:
        target()
    except Exception as e:
        if not stop_event.is_set():
            ui.show_error(f"Worker '{name}' stopped unexpectedly: {e}")


def safe_shutdown(component, ui: ConsoleUI) -> None:
    if component is None:
        return
    try:
        component.shutdown()
    except Exception as e:
        ui.show_error(f"Shutdown warning: {e}")


def main() -> None:
    args = parse_args()
    ui = ConsoleUI()
    stop_event = threading.Event()
    discovery = None
    chat = None
    threads = []
    exit_code = 0

    try:
        # Sockets should bind inside __init__ so port conflicts fail fast
        discovery = DiscoveryManager(args.name, args.port, args.bcast, ui, stop_event)
        chat = ChatManager(args.name, args.port, discovery, ui, stop_event)
        dispatcher = CommandDispatcher(ui, discovery, chat)

        ui.show_system(f"Listening on TCP port {args.port}")
        ui.show_system(f"Broadcasting presence on UDP port {DEFAULT_UDP_PORT}")

        workers = [
            ("udp-bcast", discovery.broadcast_loop),
            ("udp-listen", discovery.listen_loop),
            ("tcp-accept", chat.accept_loop),
        ]
        threads = [
            threading.Thread(
                target=_run_worker,
                args=(w_name, fn, ui, stop_event),
                name=w_name,
                daemon=True,
            )
            for w_name, fn in workers
        ]
        for t in threads:
            t.start()

        ui.run_loop(dispatcher.dispatch)

    except KeyboardInterrupt:
        pass
    except OSError as e:
        ui.show_error(f"Network startup failed (is TCP port {args.port} already in use?): {e}")
        exit_code = 1
    except Exception as e:
        ui.show_error(f"Fatal error: {e}")
        exit_code = 1
    finally:
        ui.stop()
        stop_event.set()
        safe_shutdown(chat, ui)
        safe_shutdown(discovery, ui)
        for t in threads:
            t.join(timeout=1.0)
        if exit_code == 0:
            ui.show_system("Bye!")

    if exit_code != 0:
        sys.exit(exit_code)


if __name__ == "__main__":
    main()
