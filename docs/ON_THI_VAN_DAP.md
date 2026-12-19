# Bài Ôn Tập Vấn Đáp Chi Tiết — LanChat_Socket (Theo phong cách Thầy Quân)

> Tài liệu này tổng hợp từ **bài chia sẻ kinh nghiệm vấn đáp MMT (Thầy Quân) trên group SV.HCMUS** và đối chiếu **chính xác từng dòng code** trên nhánh `main` của `LanChat_Socket`.

---

## Phần 0 — Phong cách hỏi của Thầy Quân & Chiến lược đạt 90–95/100

### Thang điểm thực tế sinh viên khóa trước chia sẻ
- **~65/100:** Chạy demo trơn tru, `/list` thấy nhau, và giải thích đúng **full luồng chạy** của ứng dụng.
- **90–95/100:** Mở code **chỉ đúng chức năng nào ở file nào, dòng nào**, giải thích chắc cách xử lý gói tin (TCP/UDP) và tự suy luận được **edge cases (trường hợp biên/lỗi)**.
- **Phần báo cáo / AI prompt:** Thầy có thể hỏi về cách nhóm dùng AI hoặc phần prompt AI trong báo cáo (nếu có) — phải làm chủ được mọi thứ mình đã nộp.

### 4 quy tắc sống còn trong phòng vấn đáp
1. **Tuyệt đối không bịa:** Gặp lỗi hoặc edge case mà code **chưa xử lý**, cứ nói thẳng theo mẫu:
   > *"Dạ trường hợp này nhóm em chưa xử lý. Hiện tại code sẽ chạy thành `[hành vi thật]`. Nếu sửa thì em sẽ sửa ở `[file:hàm]` bằng cách `[hướng sửa]`."*
   *(Kinh nghiệm từ các anh/chị khóa trước: nói thật vẫn được điểm, bịa sai là bị trừ nặng.)*
2. **Chỉ code trong dưới 5 giây:** Học thuộc bảng **Chức năng → File:Dòng** ở Phần 2 để thầy hỏi tới đâu mở trúng ngay tới đó.
3. **Demo phải sạch và không luống cuống:** Mở sẵn Windows Firewall cho **UDP `9999`** và **TCP `5000`**. Nếu máy có Radmin VPN / VMware thì truyền thẳng `--bcast <địa_chỉ_broadcast_WiFi>` (hoặc dự phòng chạy 3 cửa sổ trên 1 máy với `--bcast 127.255.255.255`).
4. **Nếu nhóm thi ca sau:** Hỏi các nhóm trước về những ví dụ thầy hay vẽ sẵn trên bảng (dính gói TCP, rút dây mạng, trùng tên, trùng tên file...).

---

## Phần 1 — Luồng chạy tổng thể (Full Flow — mục tiêu chắc 65/100)

### 1.1 Luồng khởi chạy (`lanchat.py:28-62`)
1. `parse_args()` (`lanchat.py:13-25`) đọc `--name`, `--port` (mặc định `5000`), `--bcast` (mặc định `255.255.255.255`). Từ chối `--name` rỗng / chứa `|`, `\r`, `\n` và `--port` ngoài `1..65535`.
2. Tạo `ConsoleUI()` và `stop_event = threading.Event()` (`lanchat.py:30-31`).
3. **Mở socket sớm ngay trong `__init__`** để báo lỗi ngay nếu trùng cổng:
   - `DiscoveryManager` (`src/discovery.py:42-59`): tạo `listen_sock` (UDP bind `("", 9999)`) và `send_sock` (UDP broadcast).
   - `ChatManager` (`src/chat.py:41-49`): tạo `server_sock` (TCP bind `("", tcp_port)`, `listen(16)`).
4. Tạo `CommandDispatcher(ui, discovery, chat)` (`lanchat.py:39`).
5. Bật **3 luồng nền `daemon=True`** (`lanchat.py:45-46`):
   - `discovery.broadcast_loop`: cứ `3s` gửi gói `HELLO`.
   - `discovery.listen_loop`: nhận gói `HELLO`, cập nhật `PeerTable` và xóa peer quá `10s`.
   - `chat.accept_loop`: chờ kết nối TCP mới, mỗi kết nối sinh 1 luồng `_recv_loop` riêng.
6. Luồng chính (`Main`) chạy `ui.run_loop(dispatcher.dispatch)` (`lanchat.py:49`) để đọc bàn phím liên tục.

### 1.2 Bảng 6 loại luồng & Cơ chế khóa tránh Deadlock

| Luồng | Đang chờ ở đâu | Nhiệm vụ chính |
| --- | --- | --- |
| `Main` | `PromptSession.prompt()` hoặc `sys.stdin.readline()` | Đọc phím, gọi `CommandDispatcher`, chạy `finally` khi thoát |
| `broadcast_loop` | `stop_event.wait(3.0)` | Cứ `3s` gửi UDP `HELLO\|tên\|tcp_port\|status` |
| `listen_loop` | `listen_sock.recvfrom(1024)` (timeout `1.0s`) | Nghe `HELLO`, bỏ gói lỗi/tự gửi, cập nhật `PeerTable`, xóa peer im lặng `>= 10s` |
| `accept_loop` | `server_sock.accept()` (timeout `1.0s`) | Nhận kết nối TCP mới, tạo 1 luồng `tcp-recv-<ip>:<port>` riêng |
| `tcp-recv-*` / `tcp-chat-*` (`_recv_loop`) | `recv_line(conn)` | Đọc `MSG`, `FILE`, `BYE`; lưu `histories`, đếm `unread` hoặc gọi `receive_file()` |
| `file-send-<filename>` | Đọc đĩa & `sock.sendall()` | Mở socket TCP riêng để gửi file theo khối `64 KB`, không chặn chat |

**Các khóa dùng chung:**
- `PeerTable.lock` (`src/peers.py:22`): bảo vệ `peers`, `last_order`.
- `DiscoveryManager.lock` (`src/discovery.py:38`): bảo vệ `status`, `send_sock`.
- `ChatManager.lock` (`src/chat.py:34`): bảo vệ `current_peer`, `conns`, `histories`, `unread`, `all_sockets`.
- `ConsoleUI.lock` (`src/ui.py:13`): bảo vệ lệnh `print()` ra màn hình (`stdout`).
- `stop_event` (`lanchat.py:31`): cờ dừng chung cho mọi vòng lặp nền và luồng gửi/nhận file.

> **Quy tắc tránh Deadlock:** Trong `PeerTable` và `ChatManager`, chỉ đọc/cập nhật biến dùng chung và tạo sẵn chuỗi thông báo bên trong `with self.lock:`, **nhả khóa xong mới gọi `ui.show_*()` hoặc gửi/nhận socket** để không bị khóa chéo với `ConsoleUI.lock`.

### 1.3 Luồng chạy từng thao tác người dùng
- **`/list`:** `src/commands.py:39-40` → `DiscoveryManager.show_online_users()` (`src/discovery.py:115-121`) → `PeerTable.format_list()` / `list_peers()` (`src/peers.py:63-68, 86-93`).
- **`/status <online|away>`:** `src/commands.py:41-42` → `DiscoveryManager.set_status()` (`src/discovery.py:61-71`) đổi `self.status` rồi gọi thẳng `send_presence()` (`src/discovery.py:73-82`) để phát ngay, **không chờ chu kỳ 3s**.
- **`/chat <tên|số>`:** `src/commands.py:43-47` → `ChatManager.open_chat()` (`src/chat.py:137-179`): tìm peer qua `discovery.get_peer()` → nếu chưa có socket trong `self.conns` thì `connect()` (timeout `5.0s`) và bật luồng `tcp-chat-<peer>` → đổi `current_peer`, reset `unread[key] = 0`, in lại `histories[key]`.
- **Gõ tin nhắn thường:** `src/commands.py:26-28` → `ChatManager.send_message()` (`src/chat.py:181-204`): kiểm tra `build_msg()` → `sock.sendall()` → lưu `histories` → `ui.show_chat()`. Phía nhận chạy ở `_recv_loop()` (`src/chat.py:109-128`).
- **`/send <file>`:** `src/commands.py:48-53` (tự `.strip("\"'")`) → `ChatManager.send_file()` (`src/chat.py:206-212`) → `FileTransferManager.send_file()` (`src/filetransfer.py:18-41`) kiểm tra file rồi bật luồng `file-send-<filename>` (`_send_worker`, `src/filetransfer.py:43-81`) mở socket TCP riêng. Phía nhận: `_recv_loop()` (`src/chat.py:105-107`) giao socket cho `receive_file()` (`src/filetransfer.py:83-118`).
- **`/leave`:** `src/commands.py:54-55` → `ChatManager.leave_chat()` (`src/chat.py:214-232`): bỏ socket khỏi `conns`, gửi `BYE|<tên>\n`, gọi `_close_sock(sock)`.
- **`/quit` hoặc `Ctrl+C`:** `lanchat.py:50-61` (`finally:`) → `ui.stop()` → `stop_event.set()` → `chat.shutdown()` (`src/chat.py:234-250`) → `discovery.shutdown()` (`src/discovery.py:129-134`) → in `[*] Bye!`.

---

## Phần 2 — Bản đồ tra cứu nhanh: "Chức năng này ở đâu trong code?"

*(Luyện đến mức thầy hỏi bất kỳ dòng nào dưới đây là mở trúng file + dòng trong dưới 5 giây.)*

| Chức năng / Câu hỏi của thầy | File | Hàm / Dòng chính xác |
| --- | --- | --- |
| Kiểm tra `--name`, `--port`, `--bcast` | `lanchat.py` | `parse_args()` — dòng `13-25` |
| Bật 3 luồng nền & khối `finally` dọn dẹp | `lanchat.py` | `main()` — dòng `45-61` |
| Các hằng số `9999`, `5000`, `3.0s`, `10.0s`, `64 KB`, `5.0s`, `4096B` | `src/config.py` | dòng `4-16` |
| Nhiều cửa sổ cùng bind UDP `9999` (`SO_REUSEADDR` / `SO_REUSEPORT`) | `src/discovery.py` | `__init__()` — dòng `42-52` |
| Phát gói `HELLO` mỗi 3s | `src/discovery.py` | `send_presence()` / `broadcast_loop()` — dòng `73-88` |
| Đổi `/status` gửi ngay không chờ 3s | `src/discovery.py` | `set_status()` — dòng `61-71` |
| Nghe UDP, bỏ qua `WinError 10054`, bỏ gói rác & gói tự gửi | `src/discovery.py` | `_handle_packet()` / `listen_loop()` — dòng `90-113` |
| Timeout 10s dùng `time.monotonic()` & in ngoài lock | `src/peers.py` | `Peer.__init__()` dòng `15`; `update()` / `remove_expired()` dòng `26-61` |
| Giữ số thứ tự `/list` cho `/chat <số>` (`last_order`) | `src/peers.py` | `list_peers()` / `get_peer()` — dòng `63-84` |
| Đọc TCP chống dính/tách gói & chống đọc lẹm file (`recv_exact`, `recv_line`) | `src/protocol.py` | `recv_exact()` dòng `12-22`; `recv_line()` dòng `25-36` |
| Giữ nguyên dấu `\|` trong tin nhắn | `src/protocol.py` | `parse_message()` — dòng `98-100` |
| Chấp nhận kết nối TCP mới & tách luồng `_recv_loop` | `src/chat.py` | `accept_loop()` — dòng `69-86` |
| Lưu `conns`, `histories`, đếm `unread` & in lại lịch sử | `src/chat.py` | `_recv_loop()` dòng `109-128`; `open_chat()` dòng `137-179` |
| Kiểm tra `build_msg()` trước khi `sendall()` | `src/chat.py` | `send_message()` — dòng `189-200` |
| Đánh thức luồng `recv()` khi đóng socket (`shutdown(SHUT_RDWR)`) | `src/chat.py` | `_close_sock()` — dòng `11-22` |
| Gửi file ở luồng & socket TCP riêng, file 0 byte, tiến độ 10% | `src/filetransfer.py` | `send_file()` / `_send_worker()` — dòng `18-81` |
| Chống path traversal (`../../`) & xóa file dở không lỗi `PermissionError` | `src/filetransfer.py` | `receive_file()` — dòng `83-118` |
| Chống vỡ dòng đang gõ (`patch_stdout` + `ConsoleUI.lock`) & fallback không TTY | `src/ui.py` | `show_message()` dòng `17-19`; `_get_session()` dòng `34-44`; `run_loop()` dòng `56-84` |
| Tách lệnh `/` và bỏ dấu ngoặc kép kéo-thả Windows ở `/send` | `src/commands.py` | `dispatch()` — dòng `20-59` |

---

## Phần 3 — Ngân hàng Edge Cases "Lắt léo" kiểu Thầy Quân

### Nhóm A — 14 Edge Cases code **ĐÃ XỬ LÝ** (trả lời tự tin + chỉ thẳng dòng code)

| # | Tình huống thầy hỏi / vẽ lên bảng | Cách code xử lý | Chỉ code |
| --- | --- | --- | --- |
| 1 | **Hai tin nhắn TCP dính chung 1 gói** (`MSG\|A\|1\nMSG\|A\|2\n`) | `recv_line()` đọc 1 byte/lần và trả về ngay khi gặp `\n`, phần `MSG\|A\|2\n` còn nguyên trong bộ đệm OS để vòng lặp kế tiếp đọc tiếp. | `src/protocol.py:25-36` |
| 2 | **Một tin nhắn TCP bị cắt làm nhiều mảnh** | `recv_line()` cộng dồn byte vào `buf` tới khi thấy `\n`; với dữ liệu file thì `recv_exact()` lặp `recv(length - len(data))` tới khi đủ đúng `length` byte. | `src/protocol.py:12-36` |
| 3 | **Header `FILE\|...` dính liền byte đầu của file nhị phân** | Vì `recv_line()` chỉ đọc `sock.recv(1)` và dừng ngay tại `\n`, không bao giờ đọc lẹm sang byte dữ liệu file (khác với `recv(4096)`). | `src/protocol.py:25-36`, `src/chat.py:105-107` |
| 4 | **Kẻ xấu gửi dòng rác dài vô tận không có `\n`** | `recv_line()` kiểm tra `if len(buf) > max_bytes` (`4096` byte) thì ném `ValueError("line too long")`, `_recv_loop()` đóng kết nối đó. | `src/protocol.py:35-36`, `src/chat.py:94-97` |
| 5 | **Người dùng gõ dấu `\|` trong tin nhắn** (`A\|B\|C`) | `parse_message()` dùng `split("\|")` rồi lấy `"\|".join(parts[2:])` thay vì chỉ lấy `parts[2]`, nên giữ nguyên mọi dấu `\|` phía sau. | `src/protocol.py:98-100` |
| 6 | **Người dùng / code cố gửi tin chứa `\n` hoặc `\r`** | `build_msg()` kiểm tra trước khi `sendall()`, ném `ValueError` → chỉ in `[!] Invalid message` chứ **không làm rớt socket chat đang khỏe**. | `src/protocol.py:62-63`, `src/chat.py:189-193` |
| 7 | **Gửi header `FILE` có tên độc hại `../../evil.exe` hoặc `C:\a\b.exe`** | Đổi `\` thành `/`, gọi `os.path.basename()`, chặn rỗng / `.` / `..` → file chỉ có thể ghi bên trong `downloads/`. | `src/filetransfer.py:92-94` |
| 8 | **Gửi file rỗng `0 byte`** (có bị chia cho 0 khi tính `%`?) | `_send_worker()` có nhánh `if size == 0:` báo `100%  Done.` và return luôn, không thực hiện phép chia cho `size`. | `src/filetransfer.py:51-54` |
| 9 | **Đứt mạng giữa lúc nhận file trên Windows** (lỗi khóa file `PermissionError`) | Dùng `with open(save_path, "wb") as f:` → khi `recv_exact()` ném `EOFError`, thoát khối `with` đã **đóng file handle trước** rồi mới gọi `os.remove(save_path)` trong `except`. | `src/filetransfer.py:101-115` |
| 10 | **Chạy nhiều cửa sổ trên 1 máy cùng cổng UDP `9999` & tự nhận chính mình** | Bật `SO_REUSEADDR = 1` (và `SO_REUSEPORT` nếu hỗ trợ) **trước** `bind(("", 9999))`. `_handle_packet()` bỏ qua khi trùng cả `username` và `tcp_port`. | `src/discovery.py:44-52, 97-98` |
| 11 | **Windows báo `WinError 10054` trên UDP; hoặc user đổi giờ hệ thống** | `listen_loop()` bắt bỏ qua `ConnectionResetError`; `Peer.last_seen` dùng `time.monotonic()` (đồng hồ đơn điệu) nên đổi giờ máy tính không làm sai timeout `10s`. | `src/discovery.py:109`, `src/peers.py:15, 30, 53` |
| 12 | **Vừa `/list` xong có người mới chen vào trước khi gõ `/chat 2`** | `list_peers()` lưu snapshot thứ tự hiển thị vào `self.last_order`; `get_peer("2")` tra theo `last_order` nên vẫn vào đúng người số 2 user vừa thấy. | `src/peers.py:67, 78-83` |
| 13 | **Gõ `/leave` hoặc `/quit` khi luồng `_recv_loop()` đang kẹt ở `recv()`** | `_close_sock()` gọi `sock.shutdown(socket.SHUT_RDWR)` trước `sock.close()`, buộc `recv(1)` trả về `b""` (`EOFError`) và thoát ngay. | `src/chat.py:11-22` |
| 14 | **Đang gõ dở câu thì có tin/tiến độ đến; hoặc chạy qua pipe/`pytest`** | `patch_stdout()` tạm xóa dòng prompt, in dòng mới phía trên rồi vẽ lại `> <chữ đang gõ>`. `_get_session()` kiểm tra `isatty()` và fallback sang `sys.stdin.readline()` khi không có TTY thật. | `src/ui.py:34-44, 62-80` |

### Nhóm B — 9 Edge Cases code **CHƯA XỬ LÝ** (THÀNH THẬT thừa nhận, KHÔNG BỊA!)

| # | Câu hỏi bẫy của thầy | Trả lời trung thực đúng hành vi code hiện tại | File:Dòng liên quan | Cách sửa ngắn nếu thầy hỏi tiếp |
| --- | --- | --- | --- | --- |
| 1 | *"Hai máy đặt **trùng `--name`** thì sao?"* | *"Dạ chưa xử lý phân biệt ID. Nếu trùng cả tên lẫn cổng TCP thì gói của nhau bị lọc bỏ nhầm (`is self`); nếu khác cổng thì ghi đè nhau trong `PeerTable.peers` vì key là tên viết thường."* | `src/discovery.py:97`, `src/peers.py:29, 36` | Đổi key sang `(ip, tcp_port)` hoặc gắn thêm UUID/port vào định danh peer. |
| 2 | *"A và B **bấm `/chat` nhau đúng cùng một lúc** thì sao?"* | *"Dạ có thể tồn tại 2 kết nối TCP song song. Bên nhận dùng `conns.setdefault(key, conn)` giữ socket cũ, còn khi `/leave` chỉ đóng 1 socket nên chiều còn lại vẫn mở tới khi bên kia đóng."* | `src/chat.py:116, 161, 217` | Quy ước chỉ giữ 1 socket (ví dụ so sánh `(ip, port)` để bên nhỏ hơn chủ động đóng socket trùng). |
| 3 | *"Gửi **2 file trùng tên** hoặc 2 người gửi cùng tên file cùng lúc thì sao?"* | *"Dạ chưa xử lý đổi tên. File sau sẽ ghi đè thẳng lên `downloads/<filename>`; nếu 2 luồng ghi cùng lúc thì file có thể bị hỏng."* | `src/filetransfer.py:98, 101` | Thêm vòng lặp kiểm tra `os.path.exists()` để đổi thành `ten (1).pdf` (xem Đề 8 ở Phần 5). |
| 4 | *"Người dùng gõ 1 tin nhắn dài **hơn `4096` byte** thì sao?"* | *"Dạ phía gửi chưa chặn độ dài. Khi gửi qua, hàm `recv_line()` ở phía nhận vượt `MAX_LINE_BYTES` sẽ ném `ValueError` và `_recv_loop()` sẽ ngắt luôn kết nối chat đó."* | `src/protocol.py:35-36`, `src/chat.py:94-97` | Kiểm tra `len(payload) - 1 > MAX_LINE_BYTES` ngay trong `send_message()` trước khi `sendall()` (xem Đề 9). |
| 5 | *"**Rút dây mạng / mất Wi-Fi đột ngột** (không có `FIN`/`RST`) thì chat xử lý sao?"* | *"Dạ bên UDP sau 10s sẽ báo `went offline`, nhưng socket TCP trong `ChatManager.conns` chưa bật `SO_KEEPALIVE` nên không tự đóng ngay — chỉ phát hiện lỗi khi gửi tin mới hoặc OS timeout."* | `src/chat.py:150-154`, `src/peers.py:55` | Bật `SO_KEEPALIVE` hoặc chủ động gọi `_remove_conn()` khi `PeerTable` báo peer timeout. |
| 6 | *"Đang gửi file nặng mà bấm **`/leave`** thì file có dừng không?"* | *"Dạ không ạ. `/leave` chỉ xóa `current_peer` và đóng socket chat; luồng `file-send-*` dùng socket riêng và chỉ kiểm tra `stop_event` (chỉ bật khi `/quit` hoặc `Ctrl+C`)."* | `src/chat.py:214-232`, `src/filetransfer.py:60` | Thêm 1 `threading.Event` hủy riêng cho từng phiên chuyển file nếu muốn `/leave` hủy luôn. |
| 7 | *"Đang gửi file mà có ai **cắt ngắn / xóa bớt nội dung file trên đĩa** thì sao?"* | *"Dạ phía gửi gặp `if not chunk: break` nên dừng êm không báo lỗi rõ; còn phía nhận đọc thiếu byte sẽ ném `EOFError` và tự xóa file dở."* | `src/filetransfer.py:62-64, 105-115` | So sánh `sent < size` sau vòng lặp ở `_send_worker()` để báo lỗi rõ cho người gửi. |
| 8 | *"App có **mã hóa hoặc chống giả mạo tên** không?"* | *"Dạ chưa ạ. Tất cả bản tin `HELLO`/`MSG`/`FILE` gửi dạng plaintext và tin tưởng tên gửi kèm trong gói tin (phù hợp phạm vi đồ án mạng LAN nội bộ)."* | `src/protocol.py:48-111` | Bọc socket TCP bằng `ssl` (TLS) và thêm bước xác thực người gửi. |
| 9 | *"Có chỗ nào vẫn còn gọi `ui.*` bên trong `Lock` hoặc hơi bất tiện khi chat không?"* | *"Dạ còn 2 điểm nhỏ: (1) trong `send_presence()`, nếu gửi UDP lỗi thì `self.ui.show_error()` vẫn đang nằm trong `with self.lock:` (nhưng chỉ xảy ra khi lỗi mạng); (2) khi `current_peer is None` thì tin nhắn đến vẫn in thẳng, người dùng cần gõ `/chat <tên>` mới trả lời được."* | `src/discovery.py:74-81`, `src/chat.py:118` | Lưu thông báo lỗi vào biến `err` trong `with self.lock:`, nhả khóa xong mới gọi `show_error(err)`. |

---

## Phần 4 — Ôn xoáy từng thành viên (Hỏi sâu code & Wireshark)

### 1. Nguyễn Văn Hoàng Long (`25120095`) — `src/config.py`, `src/peers.py`, `src/discovery.py`, `src/filetransfer.py`

1. **Tại sao Discovery dùng UDP, còn Chat/File dùng TCP?**
   → Chưa biết IP nhau nên cần UDP Broadcast 1 gói tới cả mạng không cần bắt tay; mất 1 gói không sao vì `3s` sau gửi lại (`10s` mới timeout). Chat/file cần tin cậy, đúng thứ tự, không mất byte nên dùng TCP.
2. **Tại sao `DiscoveryManager` tách 2 socket `listen_sock` và `send_sock`?**
   → `listen_sock` chỉ để `bind(("", 9999))` và chờ `recvfrom()`, còn `send_sock` dùng riêng để gửi broadcast (bọc `self.lock` vì cả `broadcast_loop` và `/status` đều gọi `send_presence()`).
3. **Nếu đặt `SO_REUSEADDR = 1` *sau* `bind(("", 9999))` thì sao?**
   → Không có tác dụng; trên 1 máy cửa sổ thứ 2 sẽ báo lỗi trùng cổng (`Address already in use` / `WinError 10048`). Phải đặt **trước** `bind()`.
4. **Trong `PeerTable.update()`, tại sao tạo biến `notice` rồi ra ngoài `with self.lock:` mới gọi `self.ui.show_system(notice)`?**
   → Tránh deadlock khóa chéo giữa `PeerTable.lock` và `ConsoleUI.lock`.
5. **Tại sao `last_seen` dùng `time.monotonic()` thay vì `time.time()`?**
   → `time.monotonic()` chỉ tăng đều, không bị nhảy lùi/tới khi người dùng hoặc Windows tự đồng bộ lại giờ hệ thống.
6. **Tại sao `/send` kiểm tra `os.path.isfile()` và `build_file()` trước khi tạo luồng `_send_worker`?**
   → Để báo lỗi ngay lập tức trên màn hình nếu đường dẫn sai hoặc tên file chứa `|`/`\n`, không tạo luồng thừa.
7. **Tại sao không gửi file chung socket với chat?**
   → File vài MB sẽ chặn toàn bộ luồng/bộ đệm TCP của cuộc chat. Mở luồng `file-send-*` + socket TCP riêng giúp vừa gửi file vừa chat mượt.
8. **Giải thích ảnh Wireshark UDP (`docs/wireshark/udp_broadcast_hello.png`):**
   - Bắt trên `Adapter for loopback traffic capture` (filter `udp.port == 9999`, chạy với `--bcast 127.255.255.255`).
   - Frame `367474`: `127.0.0.1:52133 → 127.255.255.255:9999`, `Len=23`, `Frame=55 bytes`, payload `HELLO|Alice|5001|online`.
   - Alice gửi đều mỗi `~3.0s` (`8.770`, `11.777`, `14.780`, `17.788`, `20.790`, `23.801`). Khi gõ `/status away`, gói `24.866` (`Len=21`, giảm 2 byte từ `online` → `away`) xuất hiện chỉ sau **`~1.07s`** — chứng minh `set_status()` gửi ngay chứ không chờ hết timer. Bob (`52536`) gửi đều `Len=21` mỗi `~3.0s`.

---

### 2. Nguyễn Việt Long (`25120096`) — `src/protocol.py`, `src/chat.py`

1. **TCP khác UDP thế nào ở tầng ứng dụng (framing)?**
   → UDP giữ nguyên ranh giới từng datagram; TCP là dòng byte liền mạch không có ranh giới nên phải tự phân cách bằng `|` và `\n` + 2 hàm `recv_line()` và `recv_exact()`.
2. **Tại sao `recv_line()` lại đọc từng byte một (`sock.recv(1)`) thay vì `recv(4096)`?**
   → Vì gói `FILE|sender|filename|size\n<raw bytes>` có byte nhị phân nằm sát ngay sau `\n`. Nếu dùng `recv(4096)` sẽ nuốt mất phần đầu file vào bộ đệm dòng.
3. **`recv_exact()` xử lý thế nào nếu `sock.recv()` chỉ trả về một phần hoặc trả về `b""`?**
   → Lặp `sock.recv(length - len(data))` cộng dồn vào `bytearray` cho tới khi đủ `length` byte; nếu nhận `b""` (đối phương đóng sớm) thì ném `EOFError`.
4. **Trong `src/protocol.py:100`, tại sao dùng `"|".join(parts[2:])`?**
   → Để nếu người dùng gõ tin nhắn có chứa ký tự `|` (vd `A|B|C`), `parse_message()` vẫn ghép lại đầy đủ thành `"A|B|C"` thay vì mất phần sau dấu `|`.
5. **Trong `ChatManager`, `self.conns`, `self.histories`, `self.unread` lưu gì?**
   → `conns`: `dict` tên viết thường → socket TCP đang mở (giúp chuyển qua lại `/chat` không phải bắt tay lại). `histories`: `dict` → list `(sender, text)` để in lại khi mở chat. `unread`: `dict` → số tin chưa đọc khi đang chat với người khác.
6. **Tại sao `open_chat()` chỉ gọi `sock.connect()` khi `key not in self.conns`?**
   → Tái sử dụng kết nối TCP đã mở (hoặc đã được bên kia kết nối tới trước đó qua `accept_loop`).
7. **Tại sao `/leave` và `shutdown()` lại dùng `_close_sock()` (có `shutdown(SHUT_RDWR)`) mà không gọi mỗi `sock.close()`?**
   → Gọi `close()` từ luồng khác không phải lúc nào cũng đánh thức ngay luồng đang chặn ở `recv()`. `shutdown(SHUT_RDWR)` ép kết thúc 2 chiều để luồng `_recv_loop()` thoát sạch tức thì.
8. **Giải thích ảnh Wireshark TCP (`docs/wireshark/tcp_three_way_handshake.png`):**
   - Bắt trên `Adapter for loopback traffic capture` (filter `tcp.port == 5002`).
   - **Bắt tay 3 bước:** `#193134` `61839 → 5002 [SYN] Seq=0 Win=65535 MSS=65495 WS=256 SACK_PERM` → `#193135` `[SYN, ACK] Seq=0 Ack=1` → `#193136` `[ACK] Seq=1 Ack=1` (`ESTABLISHED`).
   - **Truyền tin cậy:** `#196382` `[PSH, ACK] Len=16` gửi `MSG|Alice|hello\n` (byte cuối `0x0a` là `\n`), `#196383` Bob trả `[ACK] Ack=17` (`1 + 16`). `#283569` Bob gửi `Len=11`, `#283572` Alice trả `[ACK] Ack=12` (`1 + 11`).
   - **Nói trung thực nếu thầy hỏi `[FIN, ACK]` ở đâu:** Ảnh chụp lúc Wireshark còn đang bắt (*live capture in progress*), trước khi gõ `/leave`, nên chưa có đoạn `BYE` và `[FIN, ACK]`.

---

### 3. Tạ Tấn Long (`25120097`) — `src/ui.py`, `src/commands.py`, `lanchat.py`

1. **Làm sao vừa gõ dở tin nhắn vừa nhận tin mới mà không vỡ dòng?**
   → `ConsoleUI.run_loop()` bọc vòng lặp nhập bằng `with patch_stdout():` của `prompt_toolkit` (`src/ui.py:62`). Khi luồng nền gọi `print()`, thư viện xóa tạm dòng `> ...`, in tin nhắn ở trên rồi vẽ lại dòng `> ` kèm đúng chữ đang gõ dở.
2. **Tại sao chọn `prompt_toolkit` thay vì tự đọc phím bằng `msvcrt.getwch()` + `\r\033[K`?**
   → `prompt_toolkit` chạy đa nền tảng (Windows/Linux/macOS), hỗ trợ tốt tiếng Việt Unicode, phím mũi tên, xóa lùi và resize cửa sổ mà code `src/ui.py` vẫn rất gọn (`87` dòng).
3. **Tại sao `_get_session()` lại kiểm tra `isatty()` và fallback sang `sys.stdin.readline()`?**
   → Khi chạy qua pipe, Git Bash/mintty hoặc `pytest`, `PromptSession()` trên Windows có thể văng `NoConsoleScreenBufferError` do thiếu Win32 console buffer.
4. **Tại sao `ConsoleUI` cần `self.lock` dù đã có `patch_stdout()`?**
   → `patch_stdout()` giúp không đè lên dòng prompt đang gõ, còn `self.lock` giúp 2 luồng nền (ví dụ UDP notice + file progress) không in xen kẽ ký tự vào cùng 1 dòng.
5. **`daemon=True` ở `lanchat.py:46` có tác dụng gì?**
   → Đánh dấu luồng nền sẽ tự kết thúc nếu luồng `Main` thoát, tránh chương trình bị treo mãi sau khi `/quit` hoặc `Ctrl+C`.
6. **`_handle_line()` bọc `try...except Exception` (`src/ui.py:50-54`) để làm gì?**
   → Nếu 1 lệnh gây ngoại lệ không mong muốn, app chỉ in `[!] Error: ...` và giữ vòng lặp chạy tiếp thay vì văng cả chương trình.
7. **Tại sao demo trên 2 laptop cùng Wi-Fi có lúc máy A thấy B mà B không thấy A?**
   → Do máy A có card mạng ảo (Radmin VPN / VMware), Windows đẩy gói `255.255.255.255` nhầm sang card ảo. Khắc phục bằng cách truyền thẳng broadcast của Wi-Fi (vd: `--bcast 10.44.53.255`), mở Firewall hoặc Disable card VPN.

---

## Phần 5 — Cẩm nang Live-Coding (Viết thêm tính năng 5–10 dòng khi thi)

### Bảng định vị nhanh: Đề ra gì → Mở file nào?
| Dạng yêu cầu | Mở file | Chỗ sửa |
| --- | --- | --- |
| Thêm lệnh mới `/...` | `src/commands.py` | Chuỗi `if/elif` trong `CommandDispatcher.dispatch()` (dòng `35-57`) |
| Đổi cách hiển thị chữ / timestamp / nhãn | `src/ui.py` | `show_chat`, `show_system`, `show_error`, `show_progress` (dòng `21-32`) |
| Đổi định dạng gói tin / thêm gói tin mới | `src/protocol.py` | Hằng số + `build_*` + nhánh trong `parse_message()` |
| Đổi chu kỳ broadcast / timeout / lọc peer | `src/config.py`, `src/discovery.py`, `src/peers.py` | Hằng số hoặc `PeerTable.update()` / `_handle_packet()` |
| Xử lý tin nhắn (auto-reply, block, `/all`, `/clear`, chặn tin dài) | `src/chat.py` | `_recv_loop()`, `send_message()` hoặc thêm hàm mới |
| Giới hạn file / chặn đuôi file / chống ghi đè trùng tên | `src/filetransfer.py` | `send_file()` (bên gửi) hoặc `receive_file()` (bên nhận) |

---

### 10 đề mẫu thực chiến (dùng đúng tên biến/hàm thật trong repo)

#### Đề 1: Thêm lệnh `/whoami` xem tên, cổng TCP và trạng thái của mình
- **Mở `src/commands.py` -> `dispatch()`**, thêm:
```python
        elif cmd == "/whoami":
            self.ui.show_system(
                f"Name: {self.chat.name} | TCP port: {self.chat.tcp_port} | Status: {self.discovery.status}"
            )
```

#### Đề 2: Thêm lệnh `/all <tin nhắn>` gửi cho tất cả người đang online
- **Bước 1 — Thêm hàm vào `ChatManager` (`src/chat.py`):** *(đã có sẵn `socket` và `CONNECT_TIMEOUT`)*
```python
    def send_all(self, text):
        payload = (build_msg(self.name, text) + "\n").encode("utf-8")
        for peer in self.discovery.get_online_peers():
            try:
                with socket.create_connection((peer.ip, peer.tcp_port), timeout=CONNECT_TIMEOUT) as s:
                    s.sendall(payload)
            except OSError:
                pass
        self.ui.show_chat(self.name, f"(ALL) {text}")
```
- **Bước 2 — Gọi trong `src/commands.py` -> `dispatch()`:**
```python
        elif cmd == "/all" and arg:
            self.chat.send_all(arg)
```

#### Đề 3: Tự động trả lời (`auto-reply`) khi trạng thái đang là `away`
- **Mở `src/chat.py` -> `_recv_loop()`**, ngay cuối nhánh `if msg["type"] == MSG:` (sau dòng `128`):
```python
                    if self.discovery.status == "away" and not text.startswith("[Auto-reply]"):
                        reply = (build_msg(self.name, "[Auto-reply] Toi dang vang mat.") + "\n").encode("utf-8")
                        try:
                            conn.sendall(reply)
                        except OSError:
                            pass
```
*(Chặn `not text.startswith("[Auto-reply]")` để 2 máy cùng `away` không tự trả lời nhau vô tận.)*

#### Đề 4: Giới hạn dung lượng file tối đa `5 MB` khi dùng `/send`
- **Mở `src/filetransfer.py` -> `send_file()`**, ngay sau dòng `size = os.path.getsize(filepath)` (dòng `26`):
```python
        if size > 5 * 1024 * 1024:
            if self.ui:
                self.ui.show_error("File qua lon (gioi han 5 MB).")
            return None
```

#### Đề 5: Gắn thời gian `[HH:MM:SS]` vào mỗi tin nhắn chat
- **Mở `src/ui.py`**: thêm `from datetime import datetime` ở đầu file và sửa `show_chat()` (dòng `24-25`):
```python
    def show_chat(self, sender, msg):
        now = datetime.now().strftime("%H:%M:%S")
        self.show_message(f"[{now}] [{sender}] {msg}")
```

#### Đề 6: Thêm lệnh `/clear` để xóa lịch sử chat của người đang trò chuyện
- **Bước 1 — Thêm vào `ChatManager` (`src/chat.py`):**
```python
    def clear_history(self):
        with self.lock:
            if self.current_peer:
                self.histories.pop(self.current_peer.name.lower(), None)
        self.ui.show_system("Da xoa lich su chat.")
```
- **Bước 2 — Thêm vào `src/commands.py` -> `dispatch()`:**
```python
        elif cmd == "/clear":
            self.chat.clear_history()
```

#### Đề 7: Thêm lệnh `/block <tên>` để chặn tin nhắn từ 1 người
- **Bước 1 — Trong `src/chat.py`:**
  1. Thêm `self.blocked = set()` vào `ChatManager.__init__()` (gần dòng `39`).
  2. Thêm hàm `block_peer()`:
     ```python
     def block_peer(self, name):
         self.blocked.add(name.strip().lower())
         self.ui.show_system(f"Da chan tin nhan tu {name}.")
     ```
  3. Ngay đầu nhánh `if msg["type"] == MSG:` (dòng `110`), thêm:
     ```python
     if msg["sender"].lower() in self.blocked:
         continue
     ```
- **Bước 2 — Gọi trong `src/commands.py` -> `dispatch()`:**
```python
        elif cmd == "/block" and arg:
            self.chat.block_peer(arg)
```

#### Đề 8: Không ghi đè file trùng tên (`test.pdf` → `test (1).pdf`) *(vá edge case #3)*
- **Mở `src/filetransfer.py` -> `receive_file()`**, thay dòng `save_path = os.path.join(self.downloads_dir, filename)` (dòng `98`) bằng:
```python
            stem, ext = os.path.splitext(filename)
            save_path = os.path.join(self.downloads_dir, filename)
            n = 1
            while os.path.exists(save_path):
                save_path = os.path.join(self.downloads_dir, f"{stem} ({n}){ext}")
                n += 1
```

#### Đề 9: Chặn gửi tin nhắn dài hơn `MAX_LINE_BYTES` ngay ở phía gửi *(vá edge case #4)*
- **Mở `src/chat.py`**:
  1. Sửa dòng `6` thành: `from src.config import CONNECT_TIMEOUT, MAX_LINE_BYTES`
  2. Trong `send_message()`, ngay sau dòng `payload = (build_msg(self.name, text) + "\n").encode("utf-8")` (dòng `190`), thêm:
```python
        if len(payload) - 1 > MAX_LINE_BYTES:
            self.ui.show_error(f"Message too long (max {MAX_LINE_BYTES} bytes).")
            return
```

#### Đề 10: Cấm gửi file đuôi nguy hiểm (`.exe`, `.bat`, `.sh`)
- **Mở `src/filetransfer.py` -> `send_file()`**, ngay sau dòng `filename = os.path.basename(filepath)` (dòng `25`), thêm:
```python
        if os.path.splitext(filename)[1].lower() in (".exe", ".bat", ".sh"):
            if self.ui:
                self.ui.show_error("Khong cho phep gui file thuc thi.")
            return None
```

---

## Phần 6 — Diễn tập vấn đáp thử 15 phút cho cả nhóm (Mock Viva)

### Vòng 1 — Bấm giờ chỉ code (3 phút, không nhìn tài liệu)
Một bạn làm "Thầy", gọi ngẫu nhiên 10 dòng ở Phần 2; mỗi câu chỉ có **5 giây** để mở đúng file + đọc đúng tên hàm:
1. Chỗ ngăn tự nhận gói UDP của chính mình?
2. Chỗ bỏ qua lỗi `WinError 10054`?
3. Chỗ đọc header `FILE` để không lẹm byte nhị phân?
4. Chỗ giữ nguyên dấu `|` trong tin nhắn?
5. Chỗ đếm `unread`?
6. Chỗ đánh thức luồng `recv()` khi `/leave`?
7. Chỗ chống `../../evil.exe`?
8. Chỗ tránh `PermissionError` khi xóa file dở trên Windows?
9. Chỗ giữ nguyên chữ đang gõ dở?
10. Chỗ bỏ dấu ngoặc kép quanh đường dẫn `/send "..."`?

### Vòng 2 — Hỏi chéo 6 câu edge case lắt léo (6 phút)
1. Hai máy đặt **trùng `--name`** thì chuyện gì xảy ra?
2. A và B **bấm `/chat` nhau đúng cùng lúc** thì mở mấy socket?
3. Gửi **1 dòng rác 10 MB không có `\n`** vào cổng TCP 5000 thì app có tràn RAM không?
4. Đang gửi file 5 MB mà bấm **`/leave`** thì file có dừng truyền không?
5. Tại sao trong `src/discovery.py:97` lại kiểm tra cả `username` lẫn `tcp_port`?
6. Ảnh Wireshark TCP có hiện `[FIN, ACK]` không? Nếu chưa có thì giải thích sao?

### Vòng 3 — Live-coding 5 phút
Mỗi bạn tự bốc 1 đề trong 10 đề ở Phần 5, **tắt tài liệu**, tự gõ vào code tạm (sau khi test xong nhớ `git checkout -- .` để trả code sạch), chạy 2 cửa sổ thử thật cho hoạt động.

### Checklist 30 giây trước khi bước vào phòng thi
- [ ] Cả nhóm đang ở đúng nhánh `main`, code sạch (`python -m pytest -v` → `24/24 passed`).
- [ ] Đã mở Firewall Windows cho **UDP `9999`** và **TCP `5000`**.
- [ ] Biết sẵn địa chỉ `--bcast` của mạng Wi-Fi/hotspot sẽ dùng (phòng máy có Radmin VPN / VMware), và sẵn phương án dự phòng 3 cửa sổ trên 1 máy với `--bcast 127.255.255.255`.
- [ ] Thư mục `downloads/` trống, có sẵn 1 file mẫu khoảng `2–5 MB`.
- [ ] Mở sẵn 2 ảnh Wireshark (`docs/wireshark/udp_broadcast_hello.png` và `tcp_three_way_handshake.png`) + thống nhất trả lời **trung thực, minh bạch** nếu thầy hỏi về phần prompt / cách nhóm sử dụng AI.
