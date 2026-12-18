# Báo cáo kiểm thử (Test Report)

## 1. Kiểm thử tự động (`python -m pytest -v`)

Chạy trên **Windows (Python 3.14.2, pytest 9.2.0)** và **Linux (Python 3.12.16)**: đạt **24/24 passed (0 failed)**.

| File test | Phụ trách | Phạm vi kiểm tra | Kết quả |
| --- | --- | --- | --- |
| `tests/test_protocol.py` | Việt Long | `recv_exact`, `recv_line`, `HELLO`/`MSG`/`FILE`/`BYE`, giữ dấu `\|`, từ chối gói sai định dạng | 8 passed |
| `tests/test_discovery.py` | Hoàng Long | Thông báo/tìm kiếm/timeout `PeerTable`, discovery UDP nội bộ, `/status away`, bỏ qua gói lỗi và gói tự gửi | 3 passed |
| `tests/test_filetransfer.py` | Hoàng Long | Toàn vẹn dữ liệu & tiến độ, xóa file dở khi đứt mạng, chat song song khi gửi file 1 MB, báo lỗi thiếu file | 4 passed |
| `tests/test_chat.py` | Việt Long | Chat 2 chiều, `/chat <số>` & `/leave`, đếm `unread` nhiều peer & phát lại lịch sử, offline & đứt đột ngột | 4 passed |
| `tests/test_ui_and_commands.py` | Tấn Long | Định dạng & khóa luồng `ConsoleUI`, gõ dở câu khi có tin đến, bắt lỗi chung, `CommandDispatcher`, `parse_args()` | 5 passed |
| **Tổng cộng** | | | **24 passed (0 failed)** |

---

## 2. Kiểm thử tích hợp & chạy thực tế (18/18 kịch bản đạt)

Thực hiện trên 3 cửa sổ `lanchat.py` (`Alice :5001`, `Bob :5002`, `Charlie :5003`, `--bcast 127.255.255.255`) và chạy thực tế trên 2 laptop qua Wi-Fi/LAN.

| Mã | Môi trường | Người test | Kết quả | Ghi chú |
| --- | --- | --- | --- | --- |
| D-01 | 3 cửa sổ local | Tấn Long | **Đạt** | Cả 3 cùng bind UDP `9999`, tự thấy nhau trong `/list`. |
| D-02 | 2 laptop cùng Wi-Fi/LAN | Cả nhóm | **Đạt** | Thấy nhau, `/list` và `/status` chạy bình thường sau khi mở Firewall (UDP `9999`, TCP `5000`). |
| D-03 | 3 cửa sổ local | Tấn Long | **Đạt** | `/status away` và `/status online` cập nhật ngay lập tức. |
| D-04 | 3 cửa sổ local | Tấn Long | **Đạt** | Đóng `Charlie`, sau ~10 giây `Alice` báo `went offline`. |
| D-05 | Gửi UDP rác `GARBAGE\|123` | Tấn Long | **Đạt** | Bỏ qua gói lỗi, không crash app. |
| F-01 | `Alice` → `Bob` (file 2 MB) | Tấn Long | **Đạt** | Hiện `100%  Done.`, file nhận khớp SHA-256 gốc. |
| F-02 | Chat khi đang gửi file 2 MB | Tấn Long | **Đạt** | Tin nhắn đến bình thường, không bị kẹt. |
| F-03 | `/send nonexistent.pdf` | Tấn Long | **Đạt** | Báo lỗi `File not found`, app vẫn chạy tốt. |
| F-04 | Đứt mạng giữa chừng (`pytest`) | Hoàng Long / Tấn Long | **Đạt** | Đóng file handle rồi xóa sạch file dở. |
| C-01 | `Alice`, `Bob` | Tấn Long | **Đạt** | `/chat 1`, nhắn UTF-8 kèm `\|`, `/leave` gửi `BYE`. |
| C-02 | `Alice`, `Bob`, `Charlie` | Tấn Long | **Đạt** | Tin từ `Charlie` hiện `(1 unread)`/`(2 unread)`; `/chat Charlie` in lại lịch sử. |
| C-03 | `/chat UnknownUser` + `pytest` | Việt Long / Tấn Long | **Đạt** | Báo lỗi rõ ràng, xử lý đứt đột ngột và gói TCP sai. |
| U-01 | `PromptSession` + `patch_stdout()` | Tấn Long | **Đạt** | Giữ nguyên chữ đang gõ `"hello "` khi có tin đến. |
| U-02 | `ConsoleUI.lock` + `patch_stdout()` | Tấn Long | **Đạt** | Nhiều luồng in không làm xen kẽ chữ hay hỏng dòng nhập. |
| U-03 | Live CLI + `pytest` | Tấn Long | **Đạt** | `/help`, lệnh sai, chưa `/chat`, `/send "..."` và bắt lỗi chung đều ổn. |
| U-04 | Live CLI | Tấn Long | **Đạt** | Từ chối `--name "a\|b"`, `--port 0` (mã thoát `2`) và trùng port. |
| U-05 | Live CLI + `pytest` | Tấn Long | **Đạt** | `/quit` in `[*] Bye!`, thoát sạch với `Ctrl+C`/`EOFError`. |
| U-06 | 3 cửa sổ local & 2 laptop LAN | Cả nhóm | **Đạt** | Toàn bộ quy trình chạy trơn tru trên cả 2 môi trường. |
