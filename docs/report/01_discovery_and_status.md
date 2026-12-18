# Báo cáo phần 1 — Tìm kiếm người dùng & Trạng thái (UDP)

**Phụ trách:** Nguyễn Văn Hoàng Long (`25120095`)

## 1.1 Vì sao dùng UDP?
- Lúc mới bật app, chưa máy nào biết IP của nhau nên gửi 1 gói **UDP Broadcast** tới `255.255.255.255:9999` là tới được tất cả máy trong mạng mà không cần bắt tay.
- Mất lẻ 1 gói không sao vì cứ `3.0` giây (`BROADCAST_INTERVAL`) lại gửi lại và chỉ đánh dấu offline khi im lặng quá `10.0` giây (`PEER_TIMEOUT`).

## 1.2 Định dạng bản tin (`HELLO`)
```text
HELLO|<username>|<tcp_port>|<status>
```
Ví dụ: `HELLO|Quan|5000|online`, `HELLO|Minh|5001|away`.
- `<username>`: không rỗng, không chứa `|`, `\r`, `\n`.
- `<tcp_port>`: số nguyên `1..65535`.
- `<status>`: `online` hoặc `away`.

## 1.3 Cấu hình 2 socket UDP (`src/discovery.py`)
1. **`listen_sock` (`listen_loop`)**: bật `SO_REUSEADDR = 1` (và `SO_REUSEPORT = 1` nếu có) **trước** `bind(("", 9999))` để chạy được nhiều cửa sổ trên 1 máy. Timeout `1.0s` để định kỳ kiểm tra `stop_event` và gọi `remove_expired()`. Bỏ qua lỗi `ConnectionResetError` (`WinError 10054`) trên Windows.
2. **`send_sock` (dùng chung cho `broadcast_loop` và `/status`)**: bọc bằng `self.lock`, bật `SO_BROADCAST = 1`, gửi tới `(self.bcast_addr, self.udp_port)` (offline dùng `--bcast 127.255.255.255`).

Khi nhận gói, `_handle_packet()` bỏ qua gói sai định dạng và bỏ qua gói do chính mình gửi (`username == self.name and tcp_port == self.tcp_port`).

## 1.4 Bảng người dùng an toàn đa luồng (`src/peers.py`)
- Lưu theo tên viết thường trong `self.peers`, bảo vệ bằng `self.lock`.
- Phát thông báo `is now online`, `is now <status>`, `went offline` (quá `10.0s`).
- Tạo chuỗi thông báo trong `self.lock` rồi **nhả khóa trước** khi gọi `ui.show_system()` để tránh deadlock với `ConsoleUI.lock`.
- Sắp xếp theo tên và lưu `self.last_order` mỗi lần `/list` để `/chat <số>` khớp đúng dòng vừa xem.
