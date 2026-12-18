# Kịch bản demo nhóm 10 phút

**Thành viên nhóm:**
- **Nguyễn Văn Hoàng Long** (`25120095`) — Tìm người dùng UDP & Truyền file TCP
- **Nguyễn Việt Long** (`25120096`) — Giao thức & Chat TCP nhiều người
- **Tạ Tấn Long** (`25120097`) — Giao diện Console, Tích hợp & Kiểm thử

## 1. Chuẩn bị trước khi demo
- [ ] **2 máy cùng mạng LAN/Wi-Fi** (ưu tiên) **hoặc** 3 cửa sổ PowerShell trên 1 máy (`--port 5001/5002/5003` + `--bcast 127.255.255.255`).
- [ ] **Windows Firewall:** cho phép Python qua **UDP `9999`** và **TCP `5000–5005`**. *(Nếu máy có Radmin VPN / VMware thì truyền `--bcast <địa_chỉ_broadcast_WiFi>`.)*
- [ ] Cài sẵn thư viện (`python -m pip install -r requirements.txt`) và xóa sạch thư mục `downloads/`.
- [ ] Chuẩn bị 1 file mẫu khoảng `2–5 MB` (ví dụ `demo_slides.pdf`) để thấy rõ tiến độ `10% ... 100%  Done.`.
- [ ] Mở sẵn 2 ảnh trong `docs/wireshark/` phòng khi thầy hỏi.

## 2. Lịch trình 10 phút

| Thời gian | Người demo | Nội dung | Chi tiết |
| --- | --- | --- | --- |
| **0:00 – 1:00** | **Tấn Long** | Giới thiệu mô hình P2P, lý do dùng UDP (`9999`) và TCP (`--port`), mở 3 cửa sổ (`Alice`, `Bob`, `Charlie`). | — |
| **1:00 – 3:00** | **Hoàng Long** | Tự tìm nhau sau 3s, `/list`, `/status away`/`online`, tắt `Charlie` chờ 10s báo `went offline` rồi mở lại. | [demo_script_vhl.md](demo_script_vhl.md) |
| **3:00 – 5:30** | **Việt Long** | `/chat 1`, nhắn tin có dấu `\|` và tiếng Việt, `Charlie` nhắn chen báo `(1 unread)`/`(2 unread)`, `/chat Charlie` in lại lịch sử, `/leave`, thử `/chat UnknownUser`. | [demo_script_vl.md](demo_script_vl.md) |
| **5:30 – 7:15** | **Tấn Long** | Đang gõ dở (chưa Enter) khi tin nhắn và trạng thái đến -> dòng đang gõ không vỡ; gõ `/help`, `/status busy`, thử `--name "a\|b"`. | [demo_script_tl.md](demo_script_tl.md) |
| **7:15 – 9:00** | **Hoàng Long** | `/send "demo_slides.pdf"`, vừa gửi vừa chat 2 câu, mở `downloads/` kiểm tra file, thử `/send missing.pdf`. | [demo_script_vhl.md](demo_script_vhl.md) |
| **9:00 – 10:00** | **Tấn Long** | Gõ `/quit` trên 1 máy (in `[*] Bye!` và máy kia nhận `left the chat.`), bấm `Ctrl+C` trên máy còn lại (không văng traceback). | [demo_script_tl.md](demo_script_tl.md) |

## 3. Ghi chú dự phòng & hỏi đáp nhanh
- Nếu Wi-Fi trường chặn broadcast, chuyển sang **hotspot điện thoại** hoặc chạy 3 cửa sổ trên 1 máy với `--bcast 127.255.255.255`.
- **Vì sao `recv_line()` đọc 1 byte?** Để không đọc lố vào byte nhị phân nằm ngay sau dòng header `FILE|...`.
- **Vì sao tách riêng socket gửi file?** Để gửi file nặng trên luồng `file-send-*` mà không làm đứng chat.
- **Tránh deadlock thế nào?** Mọi cấu trúc dùng chung bọc `Lock`, luôn nhả khóa trước khi in ra `ConsoleUI` hoặc gọi socket.
