# Kịch bản demo — Nguyễn Việt Long

**Phụ trách:** Nguyễn Việt Long (`25120096`) — khoảng 3 phút

## Chuẩn bị
Mở 3 cửa sổ (thêm `--bcast 127.255.255.255` nếu chạy offline):
```powershell
python lanchat.py --name Alice --port 5001
python lanchat.py --name Bob   --port 5002
python lanchat.py --name Charlie --port 5003
```

## Phần A — Chat 2 chiều, `/chat <số>` và `/leave` (~1.5 phút)
1. Trên **Bob** gõ `/list`, sau đó gõ `/chat 1` để mở kết nối TCP tới Alice.
2. Trên **Bob** gõ `Hello Alice!` -> hiện `[Bob] Hello Alice!` trên cả 2 cửa sổ.
3. Trên **Alice** gõ `/chat Bob` (dùng lại kết nối trong `conns`, hiện lịch sử) và trả lời `Hi Bob, got your message!`.

## Phần B — Báo tin chưa đọc & chuyển người chat (~1 phút)
1. Khi **Bob** vẫn đang mở `/chat Alice`, sang **Charlie** gõ `/chat Bob` rồi gửi 2 tin nhắn.
2. Trên **Bob** chỉ thông báo `[*] New message from Charlie (1 unread)...` và `(2 unread)` — không bị trộn vào cuộc chat với Alice.
3. Trên **Bob** gõ `/chat Charlie` -> xóa số `unread` và in lại toàn bộ lịch sử tin nhắn của Charlie.
4. Trên **Bob** gõ `/leave` -> gửi `BYE|Bob`, bên Charlie hiện `[*] Bob left the chat.`.

## Phần C — Xử lý lỗi (~0.5 phút)
1. Trên **Bob** gõ `/chat UnknownUser` -> hiện `[!] User 'UnknownUser' is not online.`.
2. Đóng đột ngột cửa sổ **Alice** -> bên còn lại nhận thông báo rời/ngắt kết nối, không crash.
