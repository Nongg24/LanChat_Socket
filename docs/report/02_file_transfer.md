# Báo cáo phần 2 — Truyền file (TCP)

**Phụ trách:** Nguyễn Văn Hoàng Long (`25120095`)

## 2.1 Tách riêng kết nối để không chặn chat
- Dùng **TCP (`SOCK_STREAM`)** vì file cần đến đầy đủ, đúng thứ tự, không mất byte nào.
- Khi gõ `/send <file>`, `FileTransferManager.send_file()` (`src/filetransfer.py`) tạo luồng nền riêng `file-send-<filename>` và mở một **kết nối TCP riêng** tới người nhận.
- Bên nhận chấp nhận ở `accept_loop()` và giao thẳng socket cho `receive_file()`. Vì tách khỏi socket chat nên vẫn nhắn tin bình thường ngay cả khi đang gửi file nặng.

## 2.2 Đóng gói & đọc đúng ranh giới dữ liệu
```text
FILE|<sender>|<filename>|<size_in_bytes>\n<dữ liệu nhị phân của file>
```
- TCP không tự chia gói nên nếu dùng `recv(4096)` đọc header thì có thể đọc lố vào dữ liệu nhị phân phía sau `\n`.
- Phía nhận dùng `protocol.recv_line()` đọc **từng byte một** tới `\n`, sau đó lặp `protocol.recv_exact()` từng khối tối đa `64 KB` cho tới khi đủ đúng `size` byte.

## 2.3 Tiến độ & lưu file an toàn
- **Tiến độ:** báo phần trăm mỗi `10%` và `100%  Done.` (hỗ trợ cả file rỗng `0 byte`).
- **An toàn đường dẫn:** chỉ lấy tên file qua `os.path.basename(...)` (chuẩn hóa `\` thành `/`), chặn `.` và `..` để không ghi ra ngoài thư mục `downloads/`.

## 2.4 Xử lý lỗi & xóa file dở
| Trường hợp lỗi | Cách xử lý |
| --- | --- |
| File không tồn tại | Kiểm tra `os.path.isfile()` ngay trước khi tạo luồng, báo `[!] File not found: ...`. |
| Người nhận offline / không kết nối được | Bắt `OSError` / timeout trong `_send_worker()` và báo lỗi. |
| Đứt mạng giữa chừng | `recv_exact()` ném `EOFError`; khối `with open(...)` đóng file handle trước rồi mới gọi `os.remove(save_path)` để tránh `PermissionError` trên Windows. |
| Tắt app khi đang gửi/nhận | `stop_event` dừng vòng lặp và bên nhận tự xóa file dở. |
