# Nhật ký lỗi gặp phải và cách xử lý

## 1. Tìm kiếm người dùng & Truyền file (Hoàng Long)

| # | Lỗi gặp phải | Nguyên nhân | Cách xử lý |
| --- | --- | --- | --- |
| 1 | Mở nhiều cửa sổ trên 1 máy bị `Address already in use` ở UDP `9999`. | Mặc định socket UDP không cho nhiều tiến trình bind cùng cổng. | Bật `SO_REUSEADDR = 1` (và `SO_REUSEPORT = 1` nếu có) **trước** `bind(("", 9999))`. |
| 2 | Gọi `ui.show_system()` trong `PeerTable` có nguy cơ Deadlock với `ConsoleUI.lock`. | Giữ `PeerTable.lock` rồi xin thêm `ConsoleUI.lock` dễ gây khóa chéo. | Tạo chuỗi thông báo trong `self.lock`, nhả khóa rồi mới gọi `ui.show_system()`. |
| 3 | Dùng `recv(4096)` đọc header `FILE` làm hỏng dữ liệu file. | TCP không chia ranh giới gói nên đọc lố qua `\n` vào byte nhị phân. | Viết `recv_line()` đọc từng byte tới `\n`, sau đó dùng `recv_exact()` đọc từng khối `64 KB`. |
| 4 | Xóa file dở trên Windows khi đứt mạng bị `PermissionError`. | Windows khóa không cho xóa file khi handle còn mở. | Mở file bằng `with open(save_path, "wb") as f:` để đóng handle trước khi gọi `os.remove(save_path)`. |
| 5 | Windows báo `WinError 10054` trên UDP; máy offline không gửi tới `255.255.255.255`. | Windows đổi ICMP Port Unreachable thành `ConnectionResetError`; loopback cần broadcast riêng. | Bắt bỏ qua `ConnectionResetError` trong `listen_loop()`; hỗ trợ cờ `--bcast 127.255.255.255`. |
| 6 | Demo 2 laptop cùng Wi-Fi nhưng chỉ một chiều thấy nhau. | Máy có card ảo (Radmin VPN / VMware) làm gói `255.255.255.255` đi nhầm card mạng. | Truyền thẳng địa chỉ broadcast của card Wi-Fi (vd: `--bcast 10.44.53.255`), mở Firewall hoặc tắt card ảo. |
| 7 | Bản nháp `protocol.py` thiếu `<status>` ở `HELLO`, thiếu `recv_line()`; `lanchat.py` import sai. | Bản khung ban đầu viết trước khi hoàn thiện gói `src/`. | Viết lại `src/protocol.py` chuẩn 4 trường, thêm `recv_line()` và sửa import trong `lanchat.py`. |

## 2. Chat TCP & Giao thức (Việt Long)

| # | Lỗi gặp phải | Nguyên nhân | Cách xử lý |
| --- | --- | --- | --- |
| 1 | Chuyển `/chat` sang người khác làm mất kết nối cũ và tin nhắn nền. | Bản đầu đóng socket cũ mỗi lần đổi người chat. | Lưu socket đang mở trong `ChatManager.conns` kèm `histories` và `unread`. |
| 2 | Luồng `recv()` bị kẹt khi gọi `shutdown()` hoặc `/leave`. | Gọi `close()` từ luồng khác không luôn đánh thức luồng đang chờ trong `recv()`. | Viết `_close_sock()` gọi `shutdown(SHUT_RDWR)` trước khi `close()`. |
| 3 | Gửi tin chứa `\n` hoặc `\r` làm rớt kết nối TCP đang khỏe. | Đặt `build_msg()` chung khối `try` với `sendall()` nên `ValueError` bị coi như lỗi mạng. | Kiểm tra `build_msg()` trước `sendall()` để chỉ báo lỗi nhập liệu. |
| 4 | Gọi `ConsoleUI` khi đang giữ `ChatManager.lock` có thể Deadlock. | Đảo thứ tự khóa giữa `ChatManager.lock` và `ConsoleUI.lock`. | Lấy bản sao dữ liệu trong `self.lock`, nhả khóa rồi mới in hoặc gọi socket. |

## 3. Giao diện Console & Tích hợp (Tấn Long)

| # | Lỗi gặp phải | Nguyên nhân | Cách xử lý |
| --- | --- | --- | --- |
| 1 | Luồng nền in đè làm vỡ dòng người dùng đang gõ dở. | `input()` chặn luồng và không biết vùng người dùng đang gõ. | Dùng `prompt_toolkit.PromptSession` trong `with patch_stdout():` để tự vẽ lại dòng `> `. |
| 2 | Nhiều luồng in cùng lúc bị xen kẽ ký tự. | Ghi thẳng `sys.stdout` không có khóa đồng bộ. | Đưa mọi thao tác in qua `ConsoleUI` và bảo vệ bằng `ConsoleUI.lock`. |
| 3 | Kéo-thả file trên Windows (`/send "C:\..."`) báo không thấy file. | Windows tự bọc dấu nháy kép quanh đường dẫn. | Gọi `arg.strip("\"'")` trong `CommandDispatcher.dispatch()` cho lệnh `/send`. |
| 4 | Tham số sai hoặc lỗi lệnh bất ngờ làm văng chương trình. | Chưa kiểm tra CLI và thiếu bắt lỗi chung trong vòng lặp lệnh. | Kiểm tra `--name`/`--port` trong `parse_args()`, mở socket sớm, bọc `try...except` trong `_handle_line()` và dọn dẹp trong `finally:`. |
| 5 | Chạy test hoặc môi trường không có console thật bị `NoConsoleScreenBufferError`. | `Win32Output` đòi console buffer ngay lúc tạo `PromptSession()`. | Chỉ tạo `PromptSession` trong `_get_session()` khi `isatty()` đúng; nếu không tự chuyển sang `sys.stdin.readline()`. |
