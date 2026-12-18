# Kiến trúc hệ thống LanChat

## 1. Tổng quan

LanChat là ứng dụng chat và gửi file **ngang hàng (P2P)** chạy trên dòng lệnh, viết bằng Python với socket **UDP** và **TCP** chuẩn. Không cần server trung tâm, mọi máy đều chạy `lanchat.py`:

- **UDP (`9999`)**: tìm người dùng và cập nhật trạng thái (`HELLO`) bằng gói broadcast (`255.255.255.255`, hoặc `--bcast 127.255.255.255` khi test offline trên 1 máy).
- **TCP (`--port`, mặc định `5000`)**: nhắn tin (`MSG`, `BYE`) trên kết nối giữ sẵn cho từng người và gửi file (`FILE`) trên kết nối riêng để file lớn không làm kẹt chat.

```text
                       +-----------------------+
                       |      lanchat.py       |
                       | CLI, 3 luồng nền &    |
                       | dọn dẹp khi thoát     |
                       +-----------+-----------+
                                   |
                   +---------------+---------------+
                   |                               |
                   v                               v
        +---------------------+         +---------------------+
        |      ConsoleUI      |<--------|  CommandDispatcher  |
        | prompt_toolkit +    |         | 7 lệnh / và tin     |
        | patch_stdout + lock |-------->| nhắn thường         |
        +----------+----------+         +----+-----------+----+
                   ^                         |           |
       ui.show_*() |                         v           v
       (dùng lock) |              +--------------+   +---------------+
                   +--------------| DiscoveryMgr |   |  ChatManager  |
                   |              |  (UDP 9999)  |   |  (TCP --port) |
                   |              |  + PeerTable |   | conns/hist    |
                   |              +------+-------+   +-------+-------+
                   |                                         |
                   |                                         | chuyển FILE
                   |                                         v
                   |                                +------------------+
                   +--------------------------------| FileTransferMgr  |
                                                    | socket TCP riêng |
                                                    +--------+---------+
                                                             |
                                                             v
                                                    +------------------+
                                                    | src/protocol.py  |
                                                    | HELLO|MSG|FILE|  |
                                                    | BYE, recv_*      |
                                                    +------------------+
```

### Quy tắc phối hợp & tránh Deadlock
1. `lanchat.py` mở socket UDP (`DiscoveryManager`) và TCP (`ChatManager`) ngay trong `__init__` để báo lỗi sớm nếu trùng cổng.
2. Luồng `Main` chạy `ConsoleUI.run_loop(dispatcher.dispatch)` giữ dòng nhập ở đáy màn hình, các luồng nền chỉ in qua `ConsoleUI`.
3. Các lớp quản lý luôn lấy dữ liệu/tạo thông báo xong trong `with self.lock:` rồi **nhả khóa trước** khi gọi `ConsoleUI` hoặc gửi/nhận mạng, tránh khóa chéo với `ConsoleUI.lock`.

---

## 2. Mô hình luồng (Thread Model)

| Luồng | Phụ trách | Đang chờ gì | Nhiệm vụ |
| --- | --- | --- | --- |
| `Main` | Tấn Long | Bàn phím (`PromptSession.prompt()` hoặc `sys.stdin.readline()`) | Kiểm tra tham số CLI, tạo socket, bật 3 luồng nền, chạy bộ điều phối lệnh và dọn dẹp khi thoát. |
| `broadcast_loop` | Hoàng Long | `stop_event.wait(3.0)` | Cứ 3 giây gửi gói UDP `HELLO\|tên\|tcp_port\|status`. |
| `listen_loop` | Hoàng Long | `recvfrom(1024)` (timeout `1.0s`) | Nhận `HELLO`, bỏ qua gói của mình/gói lỗi, cập nhật `PeerTable` và xóa peer im lặng quá 10 giây. |
| `accept_loop` | Việt Long | `accept()` (timeout `1.0s`) | Nhận kết nối TCP mới và tạo luồng `_recv_loop` riêng cho từng kết nối. |
| `tcp-recv-<ip>:<port>` / `tcp-chat-<peer>` | Việt Long | `recv_line()` trên socket TCP | Xử lý `MSG`, `FILE`, `BYE`; lưu lịch sử và đếm `unread`. |
| `file-send-<filename>` | Hoàng Long | Đọc file & gửi qua TCP | Gửi file trên kết nối TCP riêng để không chặn chat. |

### Khóa đồng bộ dữ liệu dùng chung

| Thành phần | Khóa / Cờ | Dữ liệu bảo vệ |
| --- | --- | --- |
| `PeerTable` (`src/peers.py`) | `self.lock` | `peers`, `last_order` (giữ thứ tự `/list` cho `/chat <số>`) |
| `DiscoveryManager` (`src/discovery.py`) | `self.lock` | `status`, `send_sock` |
| `ChatManager` (`src/chat.py`) | `self.lock` | `current_peer`, `conns`, `histories`, `unread`, `all_sockets` |
| `ConsoleUI` (`src/ui.py`) | `self.lock` | Toàn bộ thao tác in ra màn hình (`show_*`) |
| `lanchat.py` | `stop_event` (`threading.Event`) | Báo dừng các vòng lặp nền và luồng gửi/nhận file khi thoát |

---

## 3. Tìm kiếm người dùng & Trạng thái (Hoàng Long)

- **Hai socket UDP (`src/discovery.py`):**
  1. `listen_sock`: bật `SO_REUSEADDR = 1` (và `SO_REUSEPORT = 1` nếu hỗ trợ) trước khi `bind(("", 9999))` để chạy được nhiều cửa sổ trên 1 máy; timeout `1.0s` để kiểm tra hết hạn và `stop_event`; bỏ qua lỗi `ConnectionResetError` (`WinError 10054`) trên Windows.
  2. `send_sock`: bật `SO_BROADCAST = 1`, bảo vệ bởi `self.lock` vì cả `broadcast_loop` và lệnh `/status` đều gọi `send_presence()`.
- **Bảng người dùng (`src/peers.py`):** lưu theo tên viết thường, xóa peer quá `10.0` giây (`PEER_TIMEOUT`), tạo thông báo `online`/`away`/`offline` trong lock rồi nhả lock mới in, và nhớ `last_order` cho `/chat <số>`.

---

## 4. Truyền file không chặn chat (Hoàng Long)

`FileTransferManager` (`src/filetransfer.py`) dùng một kết nối TCP riêng và một luồng riêng cho mỗi lần `/send`:
- **Bên gửi:** kiểm tra `os.path.isfile()` và tạo header ngay trên luồng gọi để báo lỗi sớm, sau đó bật luồng `file-send-<filename>` mở TCP mới, gửi header rồi đọc/gửi từng khối `64 KB`, báo tiến độ mỗi `10%` tới `100%  Done.`.
- **Bên nhận:** `ChatManager._recv_loop()` đọc header bằng `recv_line()` rồi chuyển socket cho `receive_file()`. Tên file được lọc qua `os.path.basename(...)` (chặn `.`, `..`, `../../`). Dữ liệu nhận qua `recv_exact()` từng khối `64 KB` trong `with open(save_path, "wb") as f:` để khi lỗi/đứt mạng thì đóng file xong mới gọi `os.remove(save_path)` (tránh `PermissionError` trên Windows).

---

## 5. Chat TCP nhiều người (Việt Long)

`ChatManager` (`src/chat.py`) mở `server_sock` trên cổng `--port` (timeout `1.0s`):
- **Giữ kết nối theo từng người (`conns`):** `/chat <tên|số>` dùng lại socket đang mở nếu có, hoặc kết nối mới (timeout `5.0s`) và tạo luồng `tcp-chat-<peer>`. Đổi người chat không làm rớt kết nối cũ.
- **Tin chưa đọc & lịch sử:** tin `MSG` luôn lưu vào `histories[key]`. Nếu `current_peer` là `None` hoặc trùng người gửi thì in ngay; nếu đang chat người khác thì tăng `unread[key]` và báo có tin mới. Khi chuyển sang người đó sẽ xóa `unread` và in lại lịch sử.
- **Đóng kết nối sạch:** `/leave` gửi `BYE|<tên>\n` rồi gọi `_close_sock()` (`shutdown(SHUT_RDWR)` + `close()`). Nếu đối phương tắt đột ngột, `EOFError`/`OSError` được bắt để dọn socket và báo `<peer> disconnected.`.

---

## 6. Giao diện Console & Tích hợp (Tấn Long)

- **Giao diện (`src/ui.py`):** dùng `prompt_toolkit.PromptSession` trong `with patch_stdout():` kết hợp `ConsoleUI.lock` để tin nhắn đến không làm vỡ chữ đang gõ và không xen kẽ ký tự. `_get_session()` chỉ tạo `PromptSession` khi `isatty()` đúng, nếu không (chạy qua pipe/test) tự dùng `sys.stdin.readline()`. `_handle_line()` bọc `try...except Exception` để không bị văng app khi gặp lỗi lệnh.
- **Điều phối lệnh (`src/commands.py`):** văn bản không bắt đầu bằng `/` gửi thẳng qua `send_message()`; 7 lệnh `/` gồm `/help`, `/quit`, `/list`, `/status`, `/chat`, `/send` (tự bỏ dấu nháy kép/đơn quanh đường dẫn kéo-thả Windows), `/leave`.
- **Khởi chạy & thoát (`lanchat.py`):** kiểm tra `--name` (khác rỗng, không chứa `|`, `\r`, `\n`) và `--port` (`1..65535`); mở socket trước khi bật 3 luồng nền; trong `finally:` luôn chạy `ui.stop()`, `stop_event.set()`, `chat.shutdown()`, `discovery.shutdown()` và in `[*] Bye!`.
