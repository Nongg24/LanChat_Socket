# Kế hoạch kiểm thử thủ công

## 0. Môi trường chạy thử

| Cách chạy | Lệnh | Lưu ý mạng / Firewall |
| --- | --- | --- |
| **Nhiều cửa sổ trên 1 máy (có Wi-Fi/LAN)** | `python lanchat.py --name Alice --port 5001`<br>`python lanchat.py --name Bob --port 5002`<br>`python lanchat.py --name Charlie --port 5003` | Mỗi cửa sổ khác `--name` và `--port`; cùng dùng chung UDP `9999` nhờ `SO_REUSEADDR`. |
| **Nhiều cửa sổ trên 1 máy (offline)** | Như trên, thêm `--bcast 127.255.255.255` | Phát gói trên loopback `127.255.255.255:9999` không cần Wi-Fi/LAN. |
| **2 máy cùng mạng LAN/Wi-Fi** | `python lanchat.py --name Quan` (máy 1)<br>`python lanchat.py --name Minh` (máy 2) | Mở Windows Firewall cho Python (`UDP 9999` và `TCP 5000`). Nếu có VPN/VMware, thêm `--bcast <broadcast_WiFi>`. |

## 1. Tìm người dùng & Trạng thái (Hoàng Long)

| Mã | Kịch bản | Cách làm | Kết quả mong đợi |
| --- | --- | --- | --- |
| D-01 | Nhiều cửa sổ trên 1 máy | Chạy 3 cửa sổ với `--port 5001`, `5002`, `5003` (offline thêm `--bcast 127.255.255.255`). | Cả 3 mở được UDP `9999`, `/list` thấy 2 người còn lại và bỏ qua gói của chính mình. |
| D-02 | 2 máy cùng LAN/Wi-Fi | Chạy trên máy A và máy B (đã mở Firewall). | Trong ~3s, mỗi máy in `[*] <tên> (<ip>) is now online` và `/list` hiện đúng IP máy kia. |
| D-03 | Đổi trạng thái (`/status`) | Gõ `/status away` trên máy B rồi `/list` trên máy A; đổi lại `/status online`. | Máy A báo `[*] B is now away` và cập nhật trạng thái trong `/list`. |
| D-04 | Hết hạn 10 giây | Đóng hoặc `/quit` máy B, đợi 10s trên máy A. | Máy A báo `[*] B (<ip>) went offline` và xóa B khỏi `/list`. |
| D-05 | Gói UDP rác | Gửi `GARBAGE\|123` vào UDP `9999`. | Chương trình bỏ qua gói lỗi, không bị sập. |

## 2. Gửi file (Hoàng Long)

| Mã | Kịch bản | Cách làm | Kết quả mong đợi |
| --- | --- | --- | --- |
| F-01 | Gửi file nhỏ & lớn | `/chat` rồi `/send` 1 file `.txt` nhỏ và 1 file `.pdf`/`.bin` vài MB. | Hiện `10% ... 100%  Done.`, file nhận lưu ở `downloads/` và giống hệt file gốc. |
| F-02 | Chat trong lúc gửi file | Gõ `/send <file_lớn>` rồi nhắn ngay 3 tin. | Tin nhắn đi và đến bình thường, không phải chờ gửi file xong. |
| F-03 | File không tồn tại | Gõ `/send nonexistent.pdf`. | Báo `[!] File not found: ...`, app vẫn chạy. |
| F-04 | Đứt mạng giữa chừng | Tắt bên gửi hoặc bên nhận khi đang gửi file lớn. | Bên nhận báo lỗi và tự xóa file dở trong `downloads/`. |

## 3. Chat TCP & Chuyển nhiều người (Việt Long)

| Mã | Kịch bản | Cách làm | Kết quả mong đợi |
| --- | --- | --- | --- |
| C-01 | Chat 2 chiều | Mở Alice & Bob, `/list`, `/chat 1` (hoặc `/chat Bob`), nhắn tin tiếng Việt có dấu `\|`, rồi `/leave`. | Tin nhắn hiện ngay cả 2 bên; `/leave` gửi `BYE` và báo `[*] Alice left the chat.`. |
| C-02 | Tin chưa đọc & đổi người chat | Bob mở `/chat Alice`, Charlie `/chat Bob` gửi 2 tin; Bob chuyển `/chat Charlie` rồi quay lại `/chat Alice`. | Bob thấy `(1 unread)` và `(2 unread)` không lẫn vào chat với Alice; `/chat Charlie` xóa đếm và in lại lịch sử. |
| C-03 | Offline / đứt kết nối / gói lỗi | Gõ `/chat UnknownUser`, tắt ngang đối phương khi đang chat, gửi `BROKEN\|x` qua TCP. | Báo lỗi hoặc ngắt kết nối gọn gàng, app vẫn phản hồi bình thường. |

## 4. Giao diện Console & Tích hợp (Tấn Long)

| Mã | Kịch bản | Cách làm | Kết quả mong đợi |
| --- | --- | --- | --- |
| U-01 | Đang gõ dở khi có tin & thông báo đến | Alice mở `/chat Bob`, gõ `hello my fri` (**chưa Enter**) trong khi Bob gửi 2 tin và Charlie đổi `/status away`. | Tin mới chèn phía trên `> hello my fri`; gõ nốt `end` + Enter gửi đúng `"hello my friend"`. |
| U-02 | Đang gõ dở khi tiến độ file chạy | Đang `/send` file lớn, gõ dở câu khi `10% .. 100%  Done.` đang in. | Tiến độ in phía trên, không làm mất hay vỡ chữ đang gõ. |
| U-03 | Bộ lệnh & dữ liệu nhập sai | Thử `/help`, `/status busy`, `/chat`, `/send`, `/send "file co dau cach.txt"`, `/unknown` và gõ chữ khi chưa `/chat`. | `/help` hiện đủ danh sách lệnh; lỗi nhập báo ngắn gọn; `/send "..."` bỏ dấu nháy; app không sập. |
| U-04 | Kiểm tra tham số & trùng cổng | Chạy `--name "a\|b"`, `--port 0`, và chạy 2 cửa sổ trùng `--port 5001`. | Từ chối tham số sai ngay lúc khởi động; trùng cổng TCP báo lỗi sớm trước khi bật luồng nền. |
| U-05 | Thoát sạch (`/quit` & `Ctrl+C`) | Thoát 1 bên bằng `/quit`, 1 bên bằng `Ctrl+C` khi đang chat. | Bên kia nhận `left the chat.`, các luồng và socket đóng sạch, in `[*] Bye!`. |
| U-06 | Chạy tổng hợp | Chạy đủ luồng từ tìm người → `/list` → `/status` → `/chat` → `unread` → `/send` → `/leave` → `/quit` trên 3 cửa sổ local và 2 máy LAN. | Mọi tính năng phối hợp ổn định, không treo luồng, không vỡ chữ. |
