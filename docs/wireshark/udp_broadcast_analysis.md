# Phân tích Wireshark — Gói UDP Broadcast Discovery

**Phụ trách:** Nguyễn Văn Hoàng Long (`25120095`)

## 1. Cách bắt gói
1. Mở Wireshark trước khi chạy LanChat.
2. Chọn card mạng:
   - **2 máy qua LAN/Wi-Fi:** chọn card **Wi-Fi** hoặc **Ethernet**.
   - **1 máy (loopback):** chọn **Adapter for loopback traffic capture** (`Npcap Loopback Adapter`) và chạy kèm `--bcast 127.255.255.255`.
3. Gõ filter:
   ```text
   udp.port == 9999
   ```
4. Chạy 2 cửa sổ `Alice` (`--port 5001`) và `Bob` (`--port 5002`). Sau ~6 giây gõ `/status away` trên Alice để thấy cả gói `online` lẫn `away`.

## 2. Ảnh chụp đã lưu
- [x] `udp_broadcast_hello.png` — bắt trên `Adapter for loopback traffic capture` (`udp.port == 9999`, `--bcast 127.255.255.255`). Frame `367474`:
  - **Null/Loopback** (trên LAN thật sẽ là **Ethernet II** Broadcast `ff:ff:ff:ff:ff:ff`)
  - **IPv4:** `Src: 127.0.0.1`, `Dst: 127.255.255.255`
  - **UDP:** `Src Port: 52133`, `Dst Port: 9999`, `Len=23` (`Frame: 55 bytes`)
  - **Data:** `HELLO|Alice|5001|online` (23 byte)
  - **Thời gian thực tế:** Alice (`52133`) gửi `Len=23` mỗi ~`3.0 s` (`8.770`, `11.777`, `14.780`, `17.788`, `20.790`, `23.801`), gửi ngay `Len=21` lúc `24.866` (~`1.07 s` sau gói trước) khi gõ `/status away`, rồi lặp lại mỗi ~`3.0 s`. Bob (`52536`) gửi `Len=21` đều mỗi ~`3.0 s`.

![Ảnh chụp UDP Broadcast Discovery](udp_broadcast_hello.png)

## 3. Giải thích ngắn
- **Vì sao dùng UDP Broadcast?** Gửi 1 gói là tới mọi máy trong mạng mà không cần biết IP trước; mất lẻ 1 gói không sao vì 3 giây sau phát tiếp và 10 giây mới xóa.
- **Đổi trạng thái tức thì:** khi chạy `/status away`, `set_status()` gọi thẳng `send_presence()` mà không chờ hết chu kỳ 3 giây.
- **Chạy nhiều cửa sổ trên 1 máy:** nhờ bật `SO_REUSEADDR` (và `SO_REUSEPORT` nếu hỗ trợ) trước khi `bind(("", 9999))`; mỗi tiến trình tự bỏ qua gói của chính mình.
