# Kịch bản demo — Nguyễn Văn Hoàng Long

**Phụ trách:** Nguyễn Văn Hoàng Long (`25120095`) — khoảng 4 phút

## Chuẩn bị
- Mở Firewall cho Python (UDP `9999`, TCP `5000–5005`).
- Để sẵn file mẫu `demo_slides.pdf` (`2–5 MB`) ở thư mục gốc.
- Chạy 2 máy cùng Wi-Fi hoặc 2 cửa sổ trên 1 máy (thêm `--bcast 127.255.255.255` nếu offline):
  ```powershell
  python lanchat.py --name Quan --port 5001
  python lanchat.py --name Minh --port 5002
  ```

## Phần A — Tìm người dùng UDP, `/list`, `/status`, timeout (~2 phút)
1. Bật `Quan`, 2 giây sau bật `Minh` -> chỉ dòng `[*] Minh (...) is now online` hiện tự động trong ~3 giây.
2. Trên `Quan` gõ `/list` để thấy danh sách đánh số, IP và trạng thái `online`.
3. Trên `Minh` gõ `/status away` -> chỉ trên `Quan` hiện ngay `[*] Minh is now away`, gõ `/list` lại thấy đổi trạng thái. Chuyển lại `/status online`.
4. Tắt `Minh` (`/quit` hoặc `Ctrl+C`), đợi ~10 giây -> trên `Quan` tự hiện `[*] Minh (...) went offline`. Mở lại `Minh`.

## Phần B — Gửi file khi đang chat (~2 phút)
1. Trên `Quan` gõ `/chat Minh` (hoặc `/chat 1`) và nhắn 1 câu.
2. Gõ `/send demo_slides.pdf`, sau đó **gõ ngay 1–2 tin nhắn** trong lúc tiến độ `10% ... 100%  Done.` đang chạy.
3. Trên `Minh` chỉ dòng `Received 'demo_slides.pdf' ... -> downloads/demo_slides.pdf` và kiểm tra dung lượng file khớp file gốc.
