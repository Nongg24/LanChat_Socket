# Báo Cáo Đồ Án — LanChat_Socket

**Môn học:** Mạng máy tính / Lập trình Socket  
**Đề tài:** Ứng dụng Chat và Gửi File trong mạng LAN (P2P trên dòng lệnh)  
**Ngôn ngữ:** Python 3.10+ (dùng `socket`, `threading` có sẵn và `prompt_toolkit`)  

**Thành viên nhóm:**
- **Nguyễn Văn Hoàng Long (MSSV: 25120095):** Tìm kiếm người dùng qua UDP (`src/discovery.py`, `src/peers.py`, `src/config.py`), gửi file qua TCP (`src/filetransfer.py`), phân tích gói tin UDP trên Wireshark.
- **Nguyễn Việt Long (MSSV: 25120096):** Giao thức đóng gói dữ liệu (`src/protocol.py`), chat TCP nhiều người (`src/chat.py`), phân tích gói tin TCP trên Wireshark.
- **Tạ Tấn Long (MSSV: 25120097):** Giao diện Console (`src/ui.py`), xử lý lệnh (`src/commands.py`), ghép nối chương trình (`lanchat.py`), kiểm thử và tổng hợp báo cáo.

---

## 1. Giới thiệu & Mục tiêu

**LanChat_Socket** là ứng dụng chat và gửi file qua mạng LAN/Wi-Fi, hoạt động theo mô hình **ngang hàng (P2P)** — không cần server trung tâm, mọi máy đều chạy chung file `lanchat.py`.

Ứng dụng chia làm 2 giao thức để tận dụng ưu điểm của từng loại:

| Giao thức | Cổng (Port) | Nhiệm vụ | Lý do chọn |
| --- | --- | --- | --- |
| **UDP** (`SOCK_DGRAM`) | `9999` (cố định) | Tìm người dùng (`HELLO`) & cập nhật trạng thái | Ban đầu chưa biết IP của nhau nên dùng UDP Broadcast gửi cho cả mạng. Mất 1 gói cũng không sao vì 3 giây sau lại gửi tiếp. |
| **TCP** (`SOCK_STREAM`) | `5000` (đổi được qua `--port`) | Nhắn tin (`MSG`, `BYE`) & gửi file (`FILE`) | Tin nhắn và file cần đến nơi đầy đủ, đúng thứ tự, không mất byte nào. |

---

## 2. Kiến trúc hệ thống & Luồng chạy

### 2.1 Sơ đồ các thành phần

```text
                       +-----------------------+
                       |      lanchat.py       |
                       | Đọc tham số, bật luồng|
                       |   & tắt app an toàn   |
                       +-----------+-----------+
                                   |
                   +---------------+---------------+
                   |                               |
                   v                               v
        +---------------------+         +---------------------+
        |      ConsoleUI      |<--------|  CommandDispatcher  |
        |   prompt_toolkit    |         | /list /chat /send   |
        |  patch_stdout+Lock  |-------->| /leave /status ...  |
        +----------+----------+         +----+-----------+----+
                   ^                         |           |
                   |                         v           v
                   |              +--------------+   +---------------+
                   +--------------| DiscoveryMgr |   |  ChatManager  |
                   |              |  (UDP 9999)  |   |  (TCP --port) |
                   |              |  + PeerTable |   |  conns/hist   |
                   |              +------+-------+   +-------+-------+
                   |                     |                   |
                   |                     v                   v
                   |              +------+-------------------+-------+
                   +--------------|        FileTransferManager       |
                                  |   mở socket TCP riêng cho /send  |
                                  +------------------+---------------+
                                                     |
                                                     v
                                          +---------------------+
                                          |   src/protocol.py   |
                                          | HELLO|MSG|FILE|BYE  |
                                          | recv_line/recv_exact|
                                          +---------------------+
```

### 2.2 Các luồng (Thread) trong chương trình

| Luồng | Phụ trách | Việc cần làm |
| --- | --- | --- |
| `Main` (luồng chính) | Tấn Long | Đọc phím người dùng gõ, gọi `CommandDispatcher` xử lý lệnh hoặc gửi tin, và tắt app khi gõ `/quit` hoặc bấm `Ctrl+C`. |
| `broadcast_loop` | Hoàng Long | Cứ `3 giây` gửi gói UDP `HELLO\|tên\|port\|trạng_thái` ra toàn mạng. |
| `listen_loop` | Hoàng Long | Nghe gói `HELLO` trên UDP `9999`, bỏ qua gói của chính mình, cập nhật `PeerTable` và xoá người im lặng quá `10 giây`. |
| `accept_loop` | Việt Long | Nghe kết nối TCP đến cổng `--port`; có người kết nối thì tạo 1 luồng `_recv_loop` riêng để đọc dữ liệu. |
| `_recv_loop` | Việt Long | Đọc từng dòng lệnh TCP (`MSG`, `FILE`, `BYE`), lưu lịch sử chat và báo tin chưa đọc. |
| `file-send-<tên_file>` | Hoàng Long | Mở kết nối TCP riêng để gửi file theo từng khúc `64 KB`, không làm kẹt việc chat. |

### 2.3 Tránh đụng độ dữ liệu (Lock)

Nhiều luồng chạy cùng lúc nên các biến dùng chung đều được bọc bằng `threading.Lock()`:
- `PeerTable.lock`: bảo vệ danh sách người online (`peers`, `last_order`).
- `DiscoveryManager.lock`: bảo vệ trạng thái (`status`) và socket gửi (`send_sock`).
- `ChatManager.lock`: bảo vệ danh sách kết nối (`conns`), lịch sử (`histories`), tin chưa đọc (`unread`) và người đang chat (`current_peer`).
- `ConsoleUI.lock`: bảo vệ màn hình in chữ để các luồng không in đè lên nhau.

**Quy tắc tránh treo (Deadlock):** Luôn lấy dữ liệu xong rồi **nhả Lock trước**, sau đó mới in ra màn hình hoặc gửi/nhận mạng.

---

## 3. Giao thức truyền tin (`src/protocol.py`)

TCP truyền dữ liệu dạng dòng byte liên tục (không tự chia gói), nên nhóm tự quy định các gói tin ngăn cách nhau bằng dấu `|` và kết thúc bằng `\n`:

| Loại gói | Giao thức | Định dạng | Ghi chú |
| --- | --- | --- | --- |
| `HELLO` | UDP | `HELLO\|<tên>\|<tcp_port>\|<trạng_thái>` | `trạng_thái` là `online` hoặc `away` |
| `MSG` | TCP | `MSG\|<người_gửi>\|<nội_dung>\n` | Nội dung không chứa xuống dòng `\r`/`\n` |
| `FILE` | TCP | `FILE\|<người_gửi>\|<tên_file>\|<số_byte>\n<dữ_liệu_file>` | Ngay sau `\n` là đúng `<số_byte>` dữ liệu nhị phân của file |
| `BYE` | TCP | `BYE\|<tên>\n` | Báo rời cuộc chat hoặc thoát app |

**Hai hàm đọc chuẩn xác:**
- `recv_line(sock)`: đọc **từng byte một** cho tới khi gặp `\n` (tối đa `4096` byte). Cách này giúp không đọc lố vào phần dữ liệu nhị phân của `FILE` nằm ngay phía sau.
- `recv_exact(sock, length)`: đọc lặp đi lặp lại cho tới khi đủ đúng `length` byte (nếu đứt kết nối giữa chừng thì báo `EOFError`).

---

## 4. Tìm kiếm người dùng & Trạng thái (Hoàng Long)

`DiscoveryManager` (`src/discovery.py`) mở sẵn 2 socket UDP ngay khi khởi động:
1. **Socket nghe (`listen_sock`):** Bật `SO_REUSEADDR` (và `SO_REUSEPORT` nếu hệ điều hành hỗ trợ) trước khi `bind(("", 9999))` để chạy được nhiều cửa sổ trên cùng 1 máy. Đặt timeout `1.0 giây` để kiểm tra ai quá `10 giây` không gửi `HELLO` thì đánh dấu offline (`PEER_TIMEOUT = 10.0`).
2. **Socket gửi (`send_sock`):** Cứ `3 giây` gửi `HELLO` một lần (`BROADCAST_INTERVAL = 3.0`), hoặc gửi ngay lập tức khi người dùng gõ `/status online|away`. Nếu chạy offline trên 1 máy thì truyền thêm `--bcast 127.255.255.255`.
3. **Bảng người dùng (`src/peers.py`):** `PeerTable` lọc bỏ gói `HELLO` của chính mình, thông báo khi có người mới vào, đổi trạng thái hoặc thoát, và nhớ thứ tự lần `/list` gần nhất để lệnh `/chat <số>` hoạt động đúng.

---

## 5. Chat TCP nhiều người (Việt Long)

`ChatManager` (`src/chat.py`) lắng nghe kết nối TCP trên cổng `--port` và quản lý nhiều cuộc chat cùng lúc:
- **Dùng lại kết nối:** Khi gõ `/chat <tên|số>`, nếu đã có socket trong `conns` thì chỉ chuyển màn hình sang người đó chứ không kết nối lại. Nếu chưa có thì mở kết nối TCP mới (timeout `5 giây`) và tạo luồng `_recv_loop` để nhận tin.
- **Tin chưa đọc & Lịch sử:** Tin nhắn đến luôn được lưu vào `histories`. Nếu đang chat đúng người đó (hoặc chưa chat với ai) thì in ra ngay. Nếu đang chat với người khác thì tăng `unread` và hiện thông báo có tin mới; khi `/chat` qua người đó sẽ in lại toàn bộ lịch sử.
- **Đóng kết nối sạch:** `/leave` gửi `BYE|<tên>\n` rồi đóng socket bằng `_close_sock()` (`shutdown(SHUT_RDWR)` trước khi `close()`) để luồng nhận thoát ngay lập tức.

---

## 6. Gửi File không chặn Chat (Hoàng Long)

`FileTransferManager` (`src/filetransfer.py`) dùng một kết nối TCP riêng cho mỗi lần `/send` để việc gửi file nặng không làm đứng chat:
- **Gửi (`send_file`):** Kiểm tra file có tồn tại không, tạo luồng phụ `file-send-<tên_file>`, kết nối TCP tới người nhận, gửi dòng header `FILE|...`, rồi đọc và gửi từng khúc `64 KB` (`65536` byte), đồng thời báo tiến độ mỗi `10%` cho tới `100% Done.`.
- **Nhận (`receive_file`):** Khi `_recv_loop` đọc được header `FILE`, nó chỉ lấy đúng tên file (`os.path.basename`) để tránh ghi đè ra ngoài thư mục `downloads/`, rồi nhận từng khúc `64 KB` ghi vào `downloads/<tên_file>`.
- **Dọn file lỗi:** Nếu đang nhận bị rớt mạng hoặc tắt app, file sẽ được đóng lại (qua `with open`) trước khi xoá bằng `os.remove()`, không để lại file hỏng trong `downloads/`.

---

## 7. Giao diện Console & Ghép nối (Tấn Long)

### 7.1 Giao diện (`src/ui.py`)
- Dùng `prompt_toolkit` (`PromptSession` + `patch_stdout()`) kết hợp `ConsoleUI.lock`. Nhờ đó khi đang gõ dở tin nhắn mà có tin mới hoặc tiến độ gửi file in ra, dòng đang gõ không bị vỡ.
- Nếu chạy trong môi trường không có màn hình terminal thật (như khi chạy test tự động), `_get_session()` tự chuyển sang đọc bằng `sys.stdin.readline()`.

### 7.2 Xử lý lệnh & Khởi chạy (`src/commands.py`, `lanchat.py`)
- `CommandDispatcher` nhận diện các lệnh `/list`, `/chat`, `/send` (tự bỏ dấu ngoặc kép nếu kéo thả file trên Windows), `/leave`, `/status`, `/help`, `/quit`; nếu không bắt đầu bằng `/` thì gửi như tin nhắn thường.
- `lanchat.py` kiểm tra `--name` và `--port`, khởi tạo các socket trước khi bật 3 luồng nền, và dọn dẹp sạch toàn bộ luồng/socket khi người dùng gõ `/quit` hoặc bấm `Ctrl+C`.

---

## 8. Phân tích gói tin Wireshark

Chi tiết xem thêm trong [docs/wireshark/udp_broadcast_analysis.md](../wireshark/udp_broadcast_analysis.md) và [docs/wireshark/tcp_handshake_analysis.md](../wireshark/tcp_handshake_analysis.md):

- **UDP (`udp.port == 9999`, bắt trên `Adapter for loopback traffic capture` với `--bcast 127.255.255.255`):**
  Gói số `367474` gửi từ `127.0.0.1:52133` tới `127.255.255.255:9999`, payload dài `23 byte` chứa `HELLO|Alice|5001|online`. Các gói `online` lặp lại khoảng mỗi `3.0 s` (`8.770`, `11.777`, `14.780`, `17.788`, `20.790`, `23.801`); khi gõ `/status away`, gói `24.866 s` (`Len=21`) được gửi ngay lập tức sau ~`1.07 s` mà không chờ hết chu kỳ 3 giây.

  ![UDP Broadcast Discovery](../wireshark/udp_broadcast_hello.png)

- **TCP (`tcp.port == 5002`, bắt trên `Adapter for loopback traffic capture`):**
  Ba gói đầu (`193134`–`193136`) thực hiện bắt tay 3 bước giữa cổng tạm `61839` của Alice và cổng nghe `5002` của Bob (`[SYN]` → `[SYN, ACK]` → `[ACK]`, `MSS=65495`, `WS=256`). Sau đó gói `196382` (`[PSH, ACK]`, `Len=16`) gửi `MSG|Alice|hello\n` và Bob trả `[ACK]` với `Ack=17` (`1 + 16`). Tương tự gói `283569` từ Bob (`Len=11`) được Alice xác nhận bằng `Ack=12` (`1 + 11`). *(Ảnh chụp trước khi gõ `/leave` nên chưa gồm đoạn `[FIN, ACK]`.)*

  ![TCP Three-Way Handshake](../wireshark/tcp_three_way_handshake.png)

---

## 9. Các lỗi thường gặp & Cách xử lý

Chi tiết xem tại [docs/problems_log.md](../problems_log.md). Tóm tắt 5 lỗi chính đã xử lý:
1. **Chạy nhiều cửa sổ trên 1 máy bị trùng cổng UDP 9999:** Bật `SO_REUSEADDR` trước khi `bind` và bắt lỗi `ConnectionResetError` trên Windows.
2. **Đọc header `FILE` bị lẹm vào dữ liệu file:** Đổi sang `recv_line()` đọc từng byte một tới `\n`, và đóng file xong mới `os.remove()` nếu nhận lỗi.
3. **Chuyển người chat làm mất kết nối cũ:** Lưu socket của từng người vào `ChatManager.conns` để dùng lại, và gọi `shutdown(SHUT_RDWR)` trước `close()`.
4. **Kẹt Lock giữa các luồng (Deadlock):** Luôn nhả Lock trước khi in ra màn hình hoặc gửi dữ liệu qua mạng.
5. **Vỡ dòng đang gõ khi có tin nhắn tới:** Dùng `patch_stdout()` của `prompt_toolkit` và `ConsoleUI.lock`.

---

## 10. Kiểm thử

Chi tiết xem tại [docs/TEST_REPORT.md](../TEST_REPORT.md) và [tests/manual_test_plan.md](../../tests/manual_test_plan.md).

- **Test tự động (`python -m pytest -v`):** Đạt **24/24 test passed** (0 lỗi) trên 5 file test (`test_protocol.py`, `test_discovery.py`, `test_filetransfer.py`, `test_chat.py`, `test_ui_and_commands.py`).
- **Test chạy thật:** Đã chạy thử 3 cửa sổ cùng lúc (`Alice`, `Bob`, `Charlie`) và chạy thực tế giữa 2 máy qua Wi-Fi với các tính năng tìm nhau, đổi trạng thái, chat nhiều người, báo tin chưa đọc, gửi file và thoát an toàn.

---

## 11. Kết luận

Ứng dụng **LanChat_Socket** đã hoàn thành đầy đủ các yêu cầu: tự động tìm người dùng trong mạng LAN bằng UDP, chat nhiều người cùng lúc bằng TCP có thông báo tin chưa đọc, gửi file nền không chặn chat kèm thanh tiến độ và dọn file lỗi, giao diện dòng lệnh mượt mà không bị vỡ chữ khi có tin đến, và vượt qua toàn bộ 24 bài test tự động.
