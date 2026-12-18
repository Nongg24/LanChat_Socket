# Báo cáo phần 4 — Giao diện Console & Tích hợp

**Phụ trách:** Tạ Tấn Long (`25120097`)

## 4.1 Giao diện Console không chặn nhập liệu (`src/ui.py`)
Trong terminal chỉ có 1 màn hình, nên tin nhắn, thông báo tìm người và tiến độ gửi file từ các luồng nền dễ in đè lên dòng người dùng đang gõ dở. `ConsoleUI` giải quyết bằng 2 cơ chế:

1. **Vẽ lại dòng nhập (`prompt_toolkit.PromptSession` + `patch_stdout()`):**
   - Hỗ trợ gõ tiếng Việt/Unicode, phím mũi tên, xoá lùi và tự vẽ lại `> <chữ đang gõ>` phía dưới mỗi khi luồng nền in thông báo.
   - `_get_session()` chỉ tạo `PromptSession()` khi stdin/stdout là terminal thật (`isatty()`). Khi chạy qua pipe/test tự động sẽ chuyển sang `sys.stdin.readline()`, tránh lỗi `NoConsoleScreenBufferError` trên Windows.
2. **Khóa xuất màn hình (`ConsoleUI.lock`):**
   - Mọi luồng đều in qua 5 hàm chuẩn: `show_message()`, `show_system()` (`[*]`), `show_chat()` (`[tên]`), `show_error()` (`[!]`), `show_progress()`. Tất cả đều bọc bằng `self.lock` để không xen kẽ ký tự.
   - Các module khác luôn nhả khóa riêng trước khi gọi `ConsoleUI` để tránh deadlock.

## 4.2 Điều phối lệnh & vòng đời chương trình (`src/commands.py`, `lanchat.py`)
- **`CommandDispatcher` (`src/commands.py`):** dòng không bắt đầu bằng `/` gửi thẳng qua `send_message()`. 7 lệnh `/` gồm `/help`, `/quit`, `/list`, `/status <online|away>`, `/chat <tên|số>`, `/send <file>` (tự bỏ dấu ngoặc kép/đơn quanh đường dẫn kéo-thả Windows) và `/leave`. Lệnh sai hoặc thiếu tham số chỉ báo hướng dẫn ngắn.
- **`lanchat.py`:**
  1. `parse_args()` kiểm tra `--name` (không rỗng, không chứa `|`, `\r`, `\n`), `--port` (`1..65535`), `--bcast` (mặc định `255.255.255.255`).
  2. Mở sẵn socket UDP `9999` và TCP `--port` ngay khi khởi tạo để báo lỗi sớm nếu trùng cổng.
  3. Bật 3 luồng nền (`broadcast_loop`, `listen_loop`, `accept_loop`, đều `daemon=True`).
  4. `_handle_line()` bọc `try...except Exception` để không văng app khi có lỗi lệnh.
  5. Khi `/quit`, `EOFError` hoặc `Ctrl+C`, khối `finally:` chạy `ui.stop()`, `stop_event.set()`, `chat.shutdown()`, `discovery.shutdown()` rồi in `[*] Bye!`.
