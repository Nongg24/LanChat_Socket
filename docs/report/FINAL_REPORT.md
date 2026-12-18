# Báo cáo đồ án — LanChat_Socket

**Thành viên nhóm:**
- Nguyễn Văn Hoàng Long (`25120095`)
- Nguyễn Việt Long (`25120096`)
- Tạ Tấn Long (`25120097`)

---

## 1. Kiến trúc hệ thống (Architecture)

LanChat_Socket là ứng dụng chat và gửi file trong mạng LAN theo mô hình **ngang hàng (P2P)**, không cần server trung tâm. Mỗi máy đều chạy cùng file `lanchat.py`.

Ứng dụng dùng cả hai giao thức:
- **UDP (cổng `9999`)**: tìm người dùng và cập nhật trạng thái (`online`/`away`). Ban đầu chưa biết IP của nhau nên dùng broadcast; mất lẻ 1 gói không sao vì 3 giây sau gửi lại.
- **TCP (cổng `--port`, mặc định `5000`)**: chat (`MSG`, `BYE`) và gửi file (`FILE`). Cần truyền đúng thứ tự, đủ byte và không mất dữ liệu.

```text
                       +-----------------------+
                       |      lanchat.py       |
                       | Đọc tham số, bật 3    |
                       | luồng nền & tắt sạch  |
                       +-----------+-----------+
                                   |
                   +---------------+---------------+
                   |                               |
                   v                               v
        +---------------------+         +---------------------+
        |      ConsoleUI      |<--------|  CommandDispatcher  |
        |   prompt_toolkit    |         | 7 lệnh / và tin     |
        |  patch_stdout+lock  |-------->| nhắn thường         |
        +----------+----------+         +----+-----------+----+
                   ^                         |           |
       ui.show_*() |                         v           v
       (dùng lock) |              +--------------+   +---------------+
                   +--------------| DiscoveryMgr |   |  ChatManager  |
                   |              |  (UDP 9999)  |   |  (TCP --port) |
                   |              |  + PeerTable |   | conns/hist    |
                   |              +------+-------+   +-------+-------+
                   |                     |                   |
                   |                     |                   | chuyển FILE
                   |                     |                   v
                   |                     |          +------------------+
                   +---------------------+----------| FileTransferMgr  |
                                         |          | socket TCP riêng |
                                         |          +--------+---------+
                                         |                   |
                                         v                   v
                                  +-------------------------------+
                                  |   src/protocol.py & config.py |
                                  |      HELLO | MSG | FILE | BYE |
                                  |     recv_line / recv_exact    |
                                  +-------------------------------+
```

**Vai trò từng file:**
- `lanchat.py`: đọc `--name`, `--port`, `--bcast`, mở socket sớm để báo lỗi nếu trùng cổng, bật 3 luồng nền và dọn dẹp khi thoát.
- `src/config.py`: lưu hằng số dùng chung (`9999`, `5000`, `3.0s`, `10.0s`, `64 KB`, `5.0s`, `4096 byte`).
- `src/peers.py` & `src/discovery.py`: gửi/nghe gói `HELLO` qua UDP, giữ danh sách người online, tự xóa người im lặng quá 10 giây.
- `src/protocol.py`: tạo/đọc 4 bản tin và cung cấp `recv_line()`, `recv_exact()`.
- `src/chat.py`: nhận kết nối TCP, giữ kết nối theo từng người (`conns`), lưu lịch sử (`histories`) và đếm tin chưa đọc (`unread`).
- `src/filetransfer.py`: mở luồng và socket TCP riêng cho mỗi lần `/send` để không chặn việc chat; nhận và lưu vào `downloads/`.
- `src/commands.py`: tách 7 lệnh `/list`, `/chat`, `/send`, `/leave`, `/status`, `/help`, `/quit` và gửi tin nhắn thường.
- `src/ui.py`: dùng `prompt_toolkit` (`PromptSession` + `patch_stdout()`) và `ConsoleUI.lock` để tin mới không làm vỡ dòng đang gõ.

---

## 2. Mô hình luồng (Thread Model)

Tất cả luồng nền đều chạy ở chế độ `daemon=True`.

| Luồng | Đang chờ ở đâu | Nhiệm vụ |
| --- | --- | --- |
| `Main` | `PromptSession.prompt()` hoặc `sys.stdin.readline()` | Đọc lệnh bàn phím, gọi `CommandDispatcher` và dọn dẹp khi `/quit` hoặc `Ctrl+C`. |
| `broadcast_loop` | `stop_event.wait(3.0)` | Cứ 3 giây gửi gói UDP `HELLO\|tên\|tcp_port\|status`. |
| `listen_loop` | `listen_sock.recvfrom(1024)` (timeout `1.0s`) | Nghe gói `HELLO`, bỏ qua gói lỗi/tự gửi, cập nhật `PeerTable` và xóa peer quá hạn 10s. |
| `accept_loop` | `server_sock.accept()` (timeout `1.0s`) | Chấp nhận kết nối TCP mới, tạo 1 luồng `_recv_loop` riêng cho mỗi kết nối. |
| `tcp-recv-*` / `tcp-chat-*` (`_recv_loop`) | `recv_line(conn)` | Đọc `MSG`, `FILE`, `BYE`; lưu lịch sử/đếm `unread` hoặc chuyển socket cho `receive_file()`. |
| `file-send-<filename>` | Đọc file & `sock.sendall()` | Mở socket TCP riêng để gửi file theo từng khối `64 KB`, không làm kẹt luồng chat. |

**Đồng bộ dữ liệu và tránh Deadlock:**

| Khóa / Cờ | File | Dữ liệu bảo vệ |
| --- | --- | --- |
| `PeerTable.lock` | `src/peers.py` | `peers`, `last_order` |
| `DiscoveryManager.lock` | `src/discovery.py` | `status`, `send_sock` |
| `ChatManager.lock` | `src/chat.py` | `current_peer`, `conns`, `histories`, `unread`, `all_sockets` |
| `ConsoleUI.lock` | `src/ui.py` | Toàn bộ lệnh in ra màn hình (`show_*`) |
| `stop_event` | `lanchat.py` | Báo dừng mọi vòng lặp nền và luồng gửi/nhận file khi thoát |

Quy tắc: đọc/cập nhật dữ liệu dùng chung và tạo chuỗi thông báo bên trong `with self.lock:`, **nhả khóa trước** rồi mới gọi `ui.show_*()` hoặc gửi/nhận mạng để tránh deadlock với `ConsoleUI.lock`.

---

## 3. Định dạng giao thức (Protocol Format)

TCP là dòng byte liên tục (không tự chia gói: hai tin có thể dính nhau hoặc một tin bị tách làm nhiều mảnh), nên giao thức dùng dấu `|` ngăn trường và `\n` kết thúc dòng header/lệnh TCP.

| Loại gói | Giao thức | Định dạng | Quy tắc hợp lệ |
| --- | --- | --- | --- |
| `HELLO` | UDP | `HELLO\|<username>\|<tcp_port>\|<status>` | Đủ 4 trường; tên không rỗng và không chứa `\|`, `\r`, `\n`; `tcp_port` từ `1..65535`; `status` là `online` hoặc `away`. |
| `MSG` | TCP | `MSG\|<sender>\|<utf-8 text>\n` | Tối thiểu 3 phần sau `split("\|")`; không chứa `\r`/`\n`; giữ dấu `\|` nhờ `"\|".join(parts[2:])`. |
| `FILE` | TCP | `FILE\|<sender>\|<filename>\|<size>\n<raw bytes>` | Header đủ 4 trường, `size >= 0`; ngay sau `\n` là đúng `size` byte dữ liệu gốc của file. |
| `BYE` | TCP | `BYE\|<username>\n` | Đủ 2 trường; báo rời cuộc chat hoặc thoát app. |

**Hai hàm đọc chuẩn xác trong `src/protocol.py`:**
- `recv_line(sock, max_bytes=4096)`: đọc **từng byte một** (`recv(1)`) tới `\n`, bỏ `\r` ở cuối và giải mã UTF-8. Cách này đảm bảo không đọc lố vào dữ liệu nhị phân của `FILE` nằm ngay sau `\n`. Nếu dòng dài hơn `4096` byte thì báo `ValueError`.
- `recv_exact(sock, length)`: lặp `sock.recv(length - len(data))` cho tới khi đủ `length` byte; nếu đối phương đóng kết nối sớm thì báo `EOFError`. Bên nhận file đọc từng khối tối đa `64 KB` rồi ghi thẳng xuống đĩa.

---

## 4. Các lỗi gặp phải và cách giải quyết (Problems Faced & Solutions)

| # | Phân hệ | Lỗi gặp phải | Nguyên nhân | Cách giải quyết |
| --- | --- | --- | --- | --- |
| 1 | Discovery | Mở nhiều cửa sổ trên 1 máy báo `Address already in use` ở UDP `9999`. | Mặc định socket UDP không cho nhiều tiến trình bind cùng cổng. | Bật `SO_REUSEADDR = 1` (và `SO_REUSEPORT = 1` nếu có) trước khi gọi `bind(("", 9999))`. |
| 2 | Discovery | Windows báo `WinError 10054` trên UDP; máy offline không gửi tới `255.255.255.255`. | Windows đổi ICMP Port Unreachable thành `ConnectionResetError`; loopback cần địa chỉ broadcast riêng. | Bỏ qua `ConnectionResetError` trong `listen_loop()`; hỗ trợ cờ `--bcast 127.255.255.255`. |
| 3 | Discovery | Demo 2 máy cùng Wi-Fi nhưng máy A thấy B còn B không thấy A. | Máy A có card ảo (Radmin VPN / VMware) nên Windows gửi `255.255.255.255` nhầm card. | Truyền thẳng địa chỉ broadcast của Wi-Fi (ví dụ `--bcast 10.44.53.255`), mở Firewall hoặc tắt card ảo. |
| 4 | File Transfer | Dùng `recv(4096)` đọc header `FILE` làm hỏng dữ liệu file. | TCP không có ranh giới gói nên đọc lố qua `\n` vào phần byte nhị phân. | Dùng `recv_line()` đọc từng byte tới `\n`, rồi dùng `recv_exact()` đọc từng khối `64 KB`. |
| 5 | File Transfer | Xóa file dở trên Windows bị `PermissionError`. | Windows không cho xóa file khi file handle chưa đóng. | Mở file bằng `with open(save_path, "wb") as f:` để tự đóng handle trước khi gọi `os.remove(save_path)`. |
| 6 | Protocol | Bản nháp thiếu `<status>` ở `HELLO`, thiếu `recv_line()`, `lanchat.py` import sai. | Bản khung ban đầu chưa khớp đề và cấu trúc thư mục `src/`. | Viết lại `src/protocol.py` đủ 4 trường `HELLO`/`FILE`, thêm `recv_line()` và sửa import trong `lanchat.py`. |
| 7 | TCP Chat | Đổi `/chat` sang người khác làm mất kết nối cũ và tin nhắn nền. | Bản đầu đóng socket cũ mỗi khi chuyển người chat. | Giữ các socket đang mở trong `ChatManager.conns` kèm `histories` và `unread`. |
| 8 | TCP Chat | Luồng `recv()` bị kẹt khi `/leave` hoặc tắt app. | Gọi `close()` từ luồng khác không luôn đánh thức luồng đang chờ `recv()`. | Viết `_close_sock()` gọi `shutdown(SHUT_RDWR)` trước `close()`. |
| 9 | TCP Chat | Gửi tin chứa `\n` làm rớt kết nối đang khỏe. | Gọi `build_msg()` cùng khối `try` với `sendall()`. | Kiểm tra `build_msg()` trước khi `sendall()` để chỉ báo lỗi nhập liệu. |
| 10 | Đa luồng | Nguy cơ Deadlock giữa khóa dữ liệu và `ConsoleUI.lock`. | Gọi `ui.show_*()` khi đang giữ `PeerTable.lock` hoặc `ChatManager.lock`. | Lấy dữ liệu và tạo thông báo trong khóa, nhả khóa rồi mới gọi `ui.show_*()`. |
| 11 | Console UI | Tin nhắn nền in đè làm vỡ dòng đang gõ; hai luồng in xen kẽ. | `input()` chặn luồng và không có khóa khi in ra `stdout`. | Dùng `prompt_toolkit` (`PromptSession` + `patch_stdout()`) và `ConsoleUI.lock`. |
| 12 | Console UI | Chạy test bị `NoConsoleScreenBufferError`; kéo-thả đường dẫn Windows dính dấu `"`. | `Win32Output` đòi console thật; Windows bọc dấu ngoặc kép quanh đường dẫn có khoảng trắng. | Khởi tạo `PromptSession` trong `_get_session()` khi `isatty()` đúng (fallback `stdin.readline()`); dùng `arg.strip("\"'")` ở `/send`. |

---

## 5. Ảnh chụp Wireshark và giải thích ngắn

Cả hai ảnh được bắt trên giao diện **`Adapter for loopback traffic capture`** với 2 tiến trình `Alice` (`--port 5001`) và `Bob` (`--port 5002`) chạy cùng `--bcast 127.255.255.255`.

### 5.1 Gói UDP Broadcast (`udp.port == 9999`)

![Ảnh chụp Wireshark gói UDP Broadcast](../wireshark/udp_broadcast_hello.png)

- **Giải thích ngắn:** Frame `367474` gửi từ `127.0.0.1:52133` đến địa chỉ broadcast `127.255.255.255:9999`, phần dữ liệu dài `23 byte` chứa chuỗi `HELLO|Alice|5001|online`. Các gói `online` của Alice lặp lại đều mỗi ~`3.0 s` (`8.770`, `11.777`, `14.780`, `17.788`, `20.790`, `23.801`). Khi gõ `/status away`, gói `24.866 s` (`Len=21`, giảm 2 byte từ `online` sang `away`) được gửi ngay sau ~`1.07 s` mà không chờ hết chu kỳ 3 giây, rồi quay lại chu kỳ ~`3.0 s`. Bob (`52536`) cũng gửi đều `Len=21` mỗi ~`3.0 s`. *(Trên mạng Wi-Fi/LAN thật, tầng 2 là `Ethernet II` với MAC đích `ff:ff:ff:ff:ff:ff`.)*

### 5.2 Bắt tay 3 bước TCP (`tcp.port == 5002`)

![Ảnh chụp Wireshark bắt tay 3 bước TCP](../wireshark/tcp_three_way_handshake.png)

- **Giải thích ngắn:** Ba gói đầu (`193134`–`193136`) là quá trình bắt tay 3 bước giữa cổng tạm `61839` của Alice và cổng nghe `5002` của Bob: `[SYN]` (`Seq=0`, `MSS=65495`, `WS=256`) → `[SYN, ACK]` (`Seq=0`, `Ack=1`) → `[ACK]` (`Seq=1`, `Ack=1`). Sau đó gói `196382` (`[PSH, ACK]`, `Len=16`) gửi `MSG|Alice|hello\n`, Bob trả `[ACK]` (`Ack=17`, đúng `1 + 16`). Tương tự gói `283569` từ Bob (`Len=11`) được Alice xác nhận bằng `[ACK]` (`Ack=12`, đúng `1 + 11`). *(Ảnh chụp trước khi gõ `/leave` nên chưa gồm đoạn `[FIN, ACK]` đóng kết nối.)*
