# Phân tích Wireshark — Bắt tay 3 bước TCP

**Phụ trách:** Nguyễn Việt Long (`25120096`)

## 1. Cách bắt gói
1. Mở Wireshark trước khi gõ `/chat`.
2. Chọn card **Wi-Fi** / **Ethernet** (nếu 2 máy) hoặc **Adapter for loopback traffic capture** (nếu 1 máy).
3. Gõ filter theo cổng TCP của người nhận (mặc định `5000`, hoặc ví dụ `5002`):
   ```text
   tcp.port == 5002
   ```
4. Chạy `Alice` (`--port 5001`) và `Bob` (`--port 5002`). Trên Alice gõ `/chat Bob`, gửi tin nhắn, đợi Bob trả lời, rồi gõ `/leave` nếu muốn bắt luôn đoạn đóng kết nối.

## 2. Ảnh chụp đã lưu
- [x] `tcp_three_way_handshake.png` — bắt trên `Adapter for loopback traffic capture` (`tcp.port == 5002`):
  - **Bắt tay 3 bước (`193134`–`193136`):** `61839 → 5002 [SYN] Seq=0 Win=65535 MSS=65495 WS=256 SACK_PERM`, `5002 → 61839 [SYN, ACK] Seq=0 Ack=1`, `61839 → 5002 [ACK] Seq=1 Ack=1`.
  - **Trao đổi tin nhắn:** Frame `196382` (`[PSH, ACK]`, `Len=16`) chứa `MSG|Alice|hello\n`, Bob xác nhận ở `196383` (`Ack=17`). Frame `283569` từ Bob (`Len=11`) được Alice xác nhận ở `283572` (`Ack=12`).
  - *(Ảnh chụp trước khi gõ `/leave` nên chưa gồm đoạn `BYE` và `[FIN, ACK]`.)*

![Ảnh chụp bắt tay 3 bước TCP](tcp_three_way_handshake.png)

## 3. Giải thích ngắn
- **Bắt tay 3 bước:** `[SYN]` → `[SYN, ACK]` → `[ACK]` thiết lập kết nối `ESTABLISHED` trước khi truyền dữ liệu.
- **Truyền tin cậy:** tin nhắn `MSG|Alice|hello\n` (`16 byte`) gửi trong gói `[PSH, ACK]`; `Ack` bên nhận tăng từ `1` lên `17` đúng bằng độ dài tin nhắn.
- **Giữ kết nối:** nhờ lưu socket trong `ChatManager.conns`, chuyển qua lại `/chat` không phải bắt tay lại. Khi `/leave` hoặc tắt app bình thường thì gửi `BYE` và `[FIN, ACK]`; khi sập đột ngột thì báo `<peer> disconnected.`.
