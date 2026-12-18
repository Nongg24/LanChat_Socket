# Đặc tả giao thức ứng dụng (Protocol)

## 1. Phân chia giao thức tầng giao vận

| Giao thức | Cổng | Mục đích |
| --- | --- | --- |
| **UDP** | `9999` (mặc định) | Tìm người dùng và báo trạng thái `online` / `away` |
| **TCP** | `5000` (đổi qua `--port`) | Nhắn tin (`MSG`, `BYE`) và gửi file nhị phân (`FILE`) |

---

## 2. Bản tin hiện diện UDP (`HELLO`) — *Hoàng Long*

Gửi mỗi `3.0` giây dưới dạng 1 datagram UTF-8 (và gửi ngay khi người dùng chạy `/status`):

```text
HELLO|<username>|<tcp_port>|<status>
```

| Trường | Ràng buộc | Ví dụ |
| --- | --- | --- |
| Loại | Đúng chữ `HELLO` | `HELLO` |
| `username` | Chuỗi UTF-8 khác rỗng; không chứa `\|`, `\r`, `\n` | `Quan` |
| `tcp_port` | Số nguyên `1..65535` | `5000` |
| `status` | Bắt buộc: `online` hoặc `away` (khi nhận tự chuyển về chữ thường) | `online` |

---

## 3. Khung truyền file TCP (`FILE`) — *Hoàng Long*

Gửi trên một kết nối TCP riêng cho mỗi lần `/send`:

```text
FILE|<sender>|<filename>|<size_in_bytes>\n<dữ liệu nhị phân của file>
```

- Dòng header kết thúc bằng `\n` và được đọc từng byte qua `recv_line()` để không đọc lố vào dữ liệu nhị phân của file.
- `filename` ở phía nhận chỉ lấy tên file (`os.path.basename(...)`) để chỉ ghi trong `downloads/`.
- Nhận đúng `<size_in_bytes>` byte bằng `recv_exact()` trên cùng kết nối; nếu đứt giữa chừng thì tự xóa file dở.

---

## 4. Bản tin chat TCP (`MSG`, `BYE`) — *Việt Long*

```text
MSG|<sender>|<utf-8 text>\n
BYE|<username>\n
```

### 4.1 Các trường dữ liệu

| Bản tin | Trường | Ràng buộc | Ví dụ |
| --- | --- | --- | --- |
| `MSG` | Loại | Đúng chữ `MSG` | `MSG` |
| `MSG` | `sender` | Tên khác rỗng, không chứa `\|`, `\r`, `\n` | `Alice` |
| `MSG` | `text` | UTF-8, không chứa `\r`/`\n`; dấu `\|` trong nội dung được giữ nguyên nhờ `split("\|")` + `"\|".join(parts[2:])` | `Check A\|B` |
| `BYE` | Loại | Đúng chữ `BYE` | `BYE` |
| `BYE` | `username` | Tên người gửi khác rỗng, không chứa `\|`, `\r`, `\n` | `Alice` |

### 4.2 Cách đọc luồng byte (`src/protocol.py`)
- **Vì sao cần `\n` + `recv_line()` / `recv_exact()`:** TCP là luồng byte liên tục nên hai bản tin có thể dính vào nhau hoặc một bản tin bị cắt làm nhiều lần `recv()`.
- `recv_line(sock, max_bytes=4096)`: đọc từng byte tới `\n` (bỏ `\r` cuối, quá `4096` byte thì báo `ValueError`).
- `recv_exact(sock, length)`: lặp `sock.recv(length - len(data))` cho tới khi đủ `length` byte hoặc báo `EOFError` nếu ngắt kết nối sớm.

### 4.3 Vòng đời kết nối chat
1. Máy A gõ `/chat <tên|số>`, nếu chưa có socket trong `conns` thì kết nối tới `tcp_port` của máy B (timeout `5.0s`). Cả hai bên giữ socket mở để gửi/nhận hai chiều bất kỳ lúc nào.
2. Nếu nhận `MSG` từ người không phải `current_peer`, lưu vào `histories`, tăng `unread` và in thông báo.
3. Khi `/leave` hoặc thoát (`/quit`, `Ctrl+C`), gửi `BYE|<username>\n` rồi đóng socket sạch. Nếu đối phương sập đột ngột không gửi `BYE`, `EOFError`/`OSError` được bắt và in `<peer> disconnected.`.
