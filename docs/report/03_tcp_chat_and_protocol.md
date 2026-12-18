# Báo cáo phần 3 — Chat TCP & Giao thức

**Phụ trách:** Nguyễn Việt Long (`25120096`)

## 3.1 Giao thức & đóng gói luồng byte (`src/protocol.py`)
Dùng **TCP (`SOCK_STREAM`)** để tin nhắn và file đến nơi tin cậy, đúng thứ tự. Vì TCP là luồng byte liên tục (có thể dính hoặc tách gói), giao thức dùng dấu `|` ngăn trường và `\n` kết thúc dòng TCP:
- `HELLO|<username>|<tcp_port>|<status>` (UDP)
- `MSG|<sender>|<text>\n` (TCP, giữ nguyên dấu `|` trong tin nhờ `"|".join(parts[2:])`)
- `FILE|<sender>|<filename>|<size>\n<raw bytes>` (TCP)
- `BYE|<username>\n` (TCP)

Hai hàm đọc chuẩn xác:
- `recv_line(sock, max_bytes=4096)`: đọc từng byte tới `\n` (bỏ `\r`, giải mã UTF-8, quá `4096` byte thì báo `ValueError`).
- `recv_exact(sock, length)`: lặp `sock.recv(length - len(data))` cho tới khi đủ `length` byte hoặc báo `EOFError`.

## 3.2 Chat TCP nhiều người (`src/chat.py`)
- **`accept_loop`:** nghe trên `--port` (timeout `1.0s`), mỗi kết nối TCP mới tạo 1 luồng `tcp-recv-<ip>:<port>`.
- **`_recv_loop`:** đọc từng dòng bằng `recv_line()`:
  - `FILE`: giao socket cho `FileTransferManager.receive_file()`.
  - `MSG`: lưu socket vào `self.conns`, lưu tin vào `self.histories[key]`. Nếu đang chat người đó (hoặc chưa chat ai) thì in ngay; nếu đang chat người khác thì tăng `self.unread[key]` và báo `(N unread)`.
  - `BYE`: xóa kết nối và in `<username> left the chat.`.
- **Chuyển chat & rời phòng:** `/chat <tên|số>` dùng lại socket trong `conns` nếu có (không kết nối thừa), xóa `unread` và in lại lịch sử. `/leave` gửi `BYE` và chỉ đóng socket của người đó.
- **Tránh Deadlock:** cập nhật dữ liệu trong `self.lock`, nhả khóa trước rồi mới gọi `ConsoleUI` hoặc socket.

## 3.3 Xử lý lỗi
| Trường hợp lỗi | Cách xử lý |
| --- | --- |
| Người dùng offline / lỗi kết nối | `get_peer()` trả `None` thì báo chưa online; lỗi `connect()` (timeout `5.0s`) báo lỗi và không đổi `current_peer`. |
| Đối phương sập giữa chừng | `EOFError`/`OSError` trong `_recv_loop()` dọn socket qua `_remove_conn()` và báo `<peer> disconnected.`. |
| Gói TCP sai định dạng / quá dài | Báo lỗi và giữ phiên nếu sai cú pháp; đóng socket lỗi nếu dòng vượt `4096` byte. |
| Tin nhắn có `\n`/`\r` | Kiểm tra `build_msg()` trước `sendall()`, báo lỗi nhập liệu mà không làm rớt kết nối. |
| Tắt app (`/quit`, `Ctrl+C`) | `shutdown()` gửi `BYE` tới mọi `conns`, gọi `_close_sock()` (`shutdown(SHUT_RDWR)` + `close()`) để các luồng `recv()` thoát ngay. |
