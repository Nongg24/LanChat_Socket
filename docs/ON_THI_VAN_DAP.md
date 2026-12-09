# Tài liệu Ôn thi Vấn đáp & Live-Coding (LanChat_Socket)

## Phần 1 — Luồng chạy tổng thể của ứng dụng (Flow)

1. **Khởi chạy (`lanchat.py` -> `main()`):**
   - Đọc tham số `--name`, `--port` (TCP, mặc định `5000`), `--bcast` (địa chỉ broadcast UDP, mặc định `255.255.255.255`).
   - Tạo `ConsoleUI`, `stop_event` (`threading.Event`), `DiscoveryManager` (mở sẵn socket UDP `9999`), `ChatManager` (mở sẵn socket TCP `--port`), và `CommandDispatcher`.
   - Bật **3 luồng nền (`daemon=True`)**:
     1. `discovery.broadcast_loop`: mỗi `3s` gửi `HELLO|name|tcp_port|status` qua UDP broadcast.
     2. `discovery.listen_loop`: nhận gói `HELLO`, bỏ qua gói của chính mình, cập nhật `PeerTable` và xóa peer im lặng quá `10s`.
     3. `chat.accept_loop`: lắng nghe kết nối TCP tới; mỗi khi có kết nối mới thì tạo thêm luồng `_recv_loop` riêng để đọc gói tin.
   - Luồng chính (**Main thread**) chạy `ui.run_loop(dispatcher.dispatch)` đọc lệnh bàn phím liên tục mà không bị tin nhắn đến làm vỡ dòng đang gõ (nhờ `prompt_toolkit.patch_stdout()`).
2. **Đóng ứng dụng (`/quit` hoặc `Ctrl+C`):**
   - `ui.stop()` + `stop_event.set()` báo mọi vòng lặp dừng.
   - `chat.shutdown()` gửi `BYE|<name>` cho các peer đang mở kết nối rồi `shutdown(SHUT_RDWR)` + `close()` toàn bộ socket TCP.
   - `discovery.shutdown()` đóng 2 socket UDP.

---

## Phần 2 — Giải thích code & Câu hỏi hay gặp theo từng người

### 1. Nguyễn Văn Hoàng Long - 25120095 (VHL) — Peer Discovery (UDP) & Truyền file (TCP)
- **File phụ trách:** `src/config.py`, `src/peers.py`, `src/discovery.py`, `src/filetransfer.py`.
- **Điểm cần nhớ trong code:**
  - **Tại sao Discovery dùng UDP, còn Chat/File dùng TCP?** UDP broadcast gửi 1 gói tới cả mạng LAN không cần biết trước IP và không cần bắt tay; mất 1 gói cũng không sao vì 3s sau lại gửi lại (`10s` mới timeout). Còn chat và file cần đúng thứ tự, không mất byte nên phải dùng TCP.
  - **Làm sao chạy nhiều cửa sổ trên cùng 1 máy cùng nghe cổng UDP `9999`?** Nhờ `SO_REUSEADDR = 1` (và `SO_REUSEPORT = 1` nếu HĐH hỗ trợ) đặt trước `bind(("", 9999))` trong `DiscoveryManager.__init__`. Để không tự nhận chính mình, `_handle_packet` kiểm tra `username == self.name and tcp_port == self.tcp_port`.
  - **Tại sao dùng `Lock` trong `PeerTable` và không gọi `ui.show_system` bên trong `with self.lock:`?** Vì nhiều luồng cùng đọc/ghi `self.peers` (`udp-listen` và `Main` khi gõ `/list`, `/chat`). In ra UI ngoài `self.lock` để tránh deadlock chéo giữa `PeerTable.lock` và `ConsoleUI.lock`.
  - **Tại sao gửi file lại mở kết nối TCP riêng (`_send_worker` trong luồng mới)?** Nếu gửi file chung luồng/socket với chat, file vài MB sẽ làm kẹt tin nhắn. Mở socket + thread riêng giúp gửi file và chat chạy song song.
  - **Xóa file lỗi khi đứt giữa chừng:** `receive_file()` mở file bằng `with open(save_path, "wb") as f:`. Nếu `recv_exact()` gặp `EOFError` hoặc lỗi mạng, khối `with` tự đóng file trước khi `os.remove(save_path)` xóa file dở trong khối `except`.

### 2. Nguyễn Việt Long - 25120096 (VL) — Giao thức (Protocol) & Chat TCP nhiều người
- **File phụ trách:** `src/protocol.py`, `src/chat.py`.
- **Điểm cần nhớ trong code:**
  - **TCP là byte-stream (không có ranh giới gói tin) — xử lý thế nào?**
    - Các gói điều khiển/chat kết thúc bằng `\n`. Hàm `recv_line()` đọc **từng byte một (`sock.recv(1)`)** cho tới `\n` nên không bao giờ đọc lẹm sang dữ liệu nhị phân của gói `FILE` nằm ngay phía sau.
    - Hàm `recv_exact(sock, length)` lặp `sock.recv(length - len(data))` cho đến khi đủ đúng `length` byte vì 1 lần `recv()` có thể chỉ nhận được một phần.
    - Tin nhắn `MSG|sender|text` dùng `"|".join(parts[2:])` để giữ nguyên ký tự `|` nếu người dùng gõ `|` trong tin nhắn.
  - **Chat nhiều người cùng lúc hoạt động ra sao (`src/chat.py`)?**
    - `self.conns`: `dict` lưu socket TCP đang mở theo tên peer (viết thường) để khi chuyển qua lại `/chat B` <-> `/chat C` không bị ngắt kết nối cũ.
    - `self.histories`: `dict` lưu list `(người_gửi, nội_dung)` cho từng peer; khi `/chat` sang peer đó sẽ in lại lịch sử.
    - `self.unread`: nếu tin nhắn đến từ người khác `self.current_peer`, tăng `self.unread[key]` và hiện thông báo `(N unread)` thay vì trộn chữ vào khung chat đang xem.
  - **Xử lý khi peer crash hoặc gửi dữ liệu lỗi:** `recv_line()` văng `EOFError`/`OSError`/`ValueError` -> `_remove_conn()` đóng socket và báo `<peer> disconnected.`. Trong `send_message()`, kiểm tra `build_msg()` trước khi `sendall()` để tin nhắn lỗi (ví dụ chứa `\n`) không làm rớt kết nối đang khỏe.

### 3. Tạ Tấn Long - 25120097 (TL) — Giao diện Console & Ghép nối luồng
- **File phụ trách:** `src/ui.py`, `src/commands.py`, `lanchat.py`.
- **Điểm cần nhớ trong code:**
  - **Làm sao vừa gõ phím vừa nhận tin nhắn không bị vỡ dòng?** `ConsoleUI.run_loop()` dùng `prompt_toolkit` với `with patch_stdout():` — thư viện tự xóa tạm dòng prompt đang gõ, in thông báo ở trên, rồi vẽ lại prompt kèm phần chữ người dùng đang gõ dở.
  - **Tại sao có `_get_session()` kiểm tra `isatty()` và fallback sang `sys.stdin.readline()`?** Trên Windows (Git Bash/mintty hoặc khi chạy `pytest` với pipe), tạo `PromptSession()` trực tiếp có thể lỗi `NoConsoleScreenBufferError`, nên chỉ khởi tạo khi `stdin`/`stdout` là terminal thật.
  - **Tại sao `ConsoleUI` có `self.lock`?** Để 2 luồng nền (ví dụ nhận file + nhận UDP) không in xen kẽ ký tự vào cùng 1 dòng.
  - **`CommandDispatcher.dispatch(text)`:** Nếu chuỗi không bắt đầu bằng `/` thì gọi `self.chat.send_message(text)`; nếu bắt đầu bằng `/` thì tách lệnh + tham số qua chuỗi `if/elif` và gọi sang `discovery` hoặc `chat`.

---

## Phần 3 — Cẩm nang viết thêm tính năng 5–10 dòng khi thi

### Bảng định vị nhanh: Đề hỏi gì -> Mở file nào?
| Loại yêu cầu từ thầy | Mở file | Sửa ở hàm / chỗ nào |
| --- | --- | --- |
| Thêm lệnh mới `/...` | `src/commands.py` | Chuỗi `if/elif` trong `CommandDispatcher.dispatch()` |
| Thay đổi giao diện dòng chữ / màu / timestamp | `src/ui.py` | Các hàm `show_chat`, `show_system`, `show_error` |
| Thay đổi gói tin / thêm loại gói tin mới | `src/protocol.py` | Thêm hằng số, `build_*`, và nhánh trong `parse_message()` |
| Đổi chu kỳ broadcast / timeout / lọc peer | `src/config.py` / `src/discovery.py` / `src/peers.py` | Hằng số hoặc `PeerTable.update()` / `DiscoveryManager` |
| Xử lý tin nhắn chat (auto-reply, block, broadcast chat, xóa lịch sử) | `src/chat.py` | `_recv_loop()` (nhận) hoặc thêm method cho `CommandDispatcher` gọi |
| Giới hạn kích thước / đuôi file / đổi thư mục lưu | `src/filetransfer.py` | `send_file()` (kiểm tra trước khi gửi) hoặc `receive_file()` |

---

### 7 đề mẫu thực chiến (mỗi đề 5–10 dòng code)

#### Đề 1: Thêm lệnh `/whoami` xem tên, cổng TCP và trạng thái hiện tại của mình
- **Mở `src/commands.py` -> `dispatch()`**, thêm:
```python
        elif cmd == "/whoami":
            self.ui.show_system(
                f"Name: {self.chat.name} | TCP port: {self.chat.tcp_port} | Status: {self.discovery.status}"
            )
```

#### Đề 2: Thêm lệnh `/all <tin nhắn>` gửi tin nhắn tới tất cả người đang online
- **Bước 1 — Thêm hàm vào `ChatManager` (`src/chat.py`):**
```python
    def send_all(self, text):
        payload = (build_msg(self.name, text) + "\n").encode("utf-8")
        for peer in self.discovery.get_online_peers():
            try:
                with socket.create_connection((peer.ip, peer.tcp_port), timeout=CONNECT_TIMEOUT) as s:
                    s.sendall(payload)
            except OSError:
                pass
        self.ui.show_chat(self.name, f"(ALL) {text}")
```
- **Bước 2 — Gọi trong `src/commands.py` -> `dispatch()`:**
```python
        elif cmd == "/all" and arg:
            self.chat.send_all(arg)
```

#### Đề 3: Tự động trả lời (`auto-reply`) khi trạng thái đang là `away`
- **Mở `src/chat.py` -> `_recv_loop()`**, ngay cuối nhánh `if msg["type"] == MSG:`, thêm:
```python
                    if self.discovery.status == "away" and not text.startswith("[Auto-reply]"):
                        reply = (build_msg(self.name, "[Auto-reply] Toi dang vang mat.") + "\n").encode("utf-8")
                        try:
                            conn.sendall(reply)
                        except OSError:
                            pass
```
*(Kiểm tra `not text.startswith("[Auto-reply]")` để 2 máy cùng `away` không tự trả lời nhau vô tận.)*

#### Đề 4: Giới hạn dung lượng file tối đa 5 MB khi dùng `/send`
- **Mở `src/filetransfer.py` -> `send_file()`**, ngay sau dòng `size = os.path.getsize(filepath)`, thêm:
```python
        if size > 5 * 1024 * 1024:
            if self.ui:
                self.ui.show_error("File qua lon (gioi han 5 MB).")
            return None
```

#### Đề 5: Gắn thời gian `[HH:MM:SS]` vào mỗi tin nhắn chat hiển thị
- **Mở `src/ui.py`**: thêm `from datetime import datetime` ở đầu file và sửa `show_chat()`:
```python
    def show_chat(self, sender, msg):
        now = datetime.now().strftime("%H:%M:%S")
        self.show_message(f"[{now}] [{sender}] {msg}")
```

#### Đề 6: Thêm lệnh `/clear` để xóa lịch sử chat của người đang trò chuyện
- **Bước 1 — Thêm vào `ChatManager` (`src/chat.py`):**
```python
    def clear_history(self):
        with self.lock:
            if self.current_peer:
                self.histories.pop(self.current_peer.name.lower(), None)
        self.ui.show_system("Da xoa lich su chat.")
```
- **Bước 2 — Thêm vào `src/commands.py` -> `dispatch()`:**
```python
        elif cmd == "/clear":
            self.chat.clear_history()
```

#### Đề 7: Thêm lệnh `/block <tên>` để chặn tin nhắn từ một người
- **Bước 1 — Trong `src/chat.py`:**
  1. Thêm `self.blocked = set()` vào `ChatManager.__init__()`.
  2. Thêm hàm `block_peer(self, name)`:
     ```python
     def block_peer(self, name):
         self.blocked.add(name.strip().lower())
         self.ui.show_system(f"Da chan tin nhan tu {name}.")
     ```
  3. Ngay đầu nhánh `if msg["type"] == MSG:` trong `_recv_loop()`, thêm:
     ```python
     if msg["sender"].lower() in self.blocked:
         continue
     ```
- **Bước 2 — Thêm vào `src/commands.py` -> `dispatch()`:**
```python
        elif cmd == "/block" and arg:
            self.chat.block_peer(arg)
```
