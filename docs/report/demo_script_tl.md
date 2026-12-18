# Kịch bản demo — Tạ Tấn Long

**Phụ trách:** Tạ Tấn Long (`25120097`) — khoảng 3 phút

## Chuẩn bị
- Cài `prompt_toolkit` (`python -m pip install -r requirements.txt`).
- Mở 2 cửa sổ (hoặc 2 máy cùng Wi-Fi; thêm `--bcast 127.255.255.255` nếu offline):
  ```powershell
  python lanchat.py --name Quan --port 5001
  python lanchat.py --name Minh --port 5002
  ```
- Chuẩn bị sẵn file mẫu `demo_slides.pdf` (`3–5 MB`).

## Phần A — Đang gõ dở khi có tin đến (~1.5 phút)
1. Trên **Quan** gõ `/chat Minh`.
2. Trên **Quan** gõ `Toi dang go do` (**chưa bấm Enter**).
3. Sang **Minh** gửi 2 tin nhắn và đổi `/status away` -> `/status online`.
4. Chỉ cho thầy xem: tin nhắn và thông báo được chèn **phía trên**, dòng `> Toi dang go do` vẫn còn nguyên. Sau đó gõ tiếp ` ne` rồi Enter để gửi bình thường.
5. Gõ `/send "demo_slides.pdf"` (có dấu ngoặc kép kiểu Windows) và thử gõ dở khi tiến độ `10% .. 100%  Done.` đang chạy.

## Phần B — Điều phối lệnh & kiểm tra tham số (~0.75 phút)
1. Gõ `/help`, thử `/ping` (lệnh sai) và `/status busy` (trạng thái sai) -> báo lỗi ngắn gọn, không sập app.
2. Mở nhanh 1 terminal chạy `python lanchat.py --name "bad|name"` -> bị `parse_args()` chặn ngay từ đầu.

## Phần C — Thoát sạch bằng `/quit` và `Ctrl+C` (~0.75 phút)
1. Trên **Minh** gõ `/quit` -> in `[*] Bye!` và thoát sạch; **Quan** nhận `[*] Minh left the chat.`.
2. Trên **Quan** bấm `Ctrl+C` -> đóng hết socket, in `[*] Bye!`, không hiện lỗi traceback.
