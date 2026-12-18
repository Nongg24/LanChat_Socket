# Báo Cáo Đồ Án: LanChat_Socket

**Môn học:** Mạng máy tính / Lập trình Socket  
**Đề tài:** Ứng dụng Chat và Truyền File trong mạng LAN (P2P trên dòng lệnh)  
**Ngôn ngữ:** Python 3.10+ (chạy kiểm thử trên Python 3.14.2, dùng `socket`, `threading` và `prompt_toolkit`)  

## Thành viên nhóm

| Họ và tên | MSSV | Phân hệ phụ trách |
| --- | --- | --- |
| **Nguyễn Văn Hoàng Long** | `25120095` | Tìm kiếm người dùng qua UDP (`src/discovery.py`, `src/peers.py`, `src/config.py`), gửi file TCP (`src/filetransfer.py`), bắt và phân tích gói UDP trên Wireshark |
| **Nguyễn Việt Long** | `25120096` | Đóng gói giao thức và đọc luồng byte (`src/protocol.py`), chat TCP nhiều người (`src/chat.py`), bắt và phân tích TCP 3-way handshake trên Wireshark |
| **Tạ Tấn Long** | `25120097` | Giao diện Console (`src/ui.py`), bộ điều phối lệnh (`src/commands.py`), ghép nối chương trình (`lanchat.py`), kiểm thử và tổng hợp báo cáo |

---

## 1. Giới thiệu bài toán và lựa chọn giao thức

LanChat_Socket là ứng dụng chat văn bản và chia sẻ file trong mạng LAN/Wi-Fi, chạy trên terminal theo mô hình ngang hàng (P2P). Mỗi người dùng đều chạy chung chương trình `lanchat.py` mà không cần server trung tâm. Chương trình tự phát hiện các máy cùng mạng, hiển thị danh sách online kèm trạng thái (`online` hoặc `away`), cho phép mở nhiều cuộc chat song song và gửi file qua một kết nối riêng.

Hệ thống tách biệt hai giao thức tầng giao vận theo tính chất dữ liệu:

| Giao thức | Cổng (Port) | Nhiệm vụ | Lý do chọn |
| --- | --- | --- | --- |
| `UDP` (`SOCK_DGRAM`) | `9999` (cố định) | Quảng bá hiện diện (`HELLO`) và trạng thái `online`/`away` | Các máy chưa biết trước địa chỉ IP của nhau nên dùng UDP Broadcast để gửi 1 datagram tới toàn mạng con mà không cần bắt tay. Nếu mất gói lẻ tẻ cũng không sai trạng thái vì 3 giây sau máy lại phát gói mới (`10` giây mới coi là offline). |
| `TCP` (`SOCK_STREAM`) | `5000` (đổi qua `--port`) | Gửi tin nhắn (`MSG`, `BYE`) và truyền file (`FILE`) | Tin nhắn và file nhị phân yêu cầu đến đúng thứ tự, đủ byte, không hỏng dữ liệu và biết rõ thời điểm đối phương ngắt kết nối. |

---

## 2. Kiến trúc hệ thống và mô hình luồng

### 2.1 Sơ đồ các thành phần

```text
                       +-----------------------+
                       |      lanchat.py       |
                       | Đọc tham số, bật 3    |
                       | luồng nền & tắt app   |
                       +-----------+-----------+
                                   |
                   +---------------+---------------+
                   |                               |
                   v                               v
        +---------------------+         +---------------------+
        |      ConsoleUI      |<--------|  CommandDispatcher  |
        |   prompt_toolkit    |  gọi    | /list /chat /send   |
        |  patch_stdout+lock  |-------->| /leave /status ...  |
        +----------+----------+         +----+-----------+----+
                   ^                         |           |
       show_*()    |                         v           v
      (dùng lock)  |              +--------------+   +---------------+
                   +--------------| DiscoveryMgr |   |  ChatManager  |
                   |              |  (UDP 9999)  |   |  (TCP --port) |
                   |              |  + PeerTable |   |  conns/hist   |
                   |              +------+-------+   +-------+-------+
                   |                     |                   |
                   |                     |   chuyển gói FILE |
                   |                     v                   v
                   |              +------+-------------------+-------+
                   +--------------|        FileTransferManager       |
                                  |  mở socket TCP riêng cho /send   |
                                  +------------------+---------------+
                                                     |
                                                     v
                                          +---------------------+
                                          |   src/protocol.py   |
                                          | HELLO|MSG|FILE|BYE  |
                                          | recv_line/recv_exact|
                                          +---------------------+
```

### 2.2 Cấu trúc thư mục mã nguồn

| Tập tin | Chức năng |
| --- | --- |
| `lanchat.py` | Đọc tham số `--name`, `--port`, `--bcast`, mở sẵn socket UDP/TCP, bật 3 luồng nền và dọn dẹp khi thoát. |
| `src/config.py` | Chứa các hằng số dùng chung: `DEFAULT_UDP_PORT = 9999`, `DEFAULT_TCP_PORT = 5000`, `BROADCAST_INTERVAL = 3.0`, `PEER_TIMEOUT = 10.0`, `FILE_CHUNK_SIZE = 65536`, `CONNECT_TIMEOUT = 5.0`, `MAX_LINE_BYTES = 4096`. |
| `src/protocol.py` | Tạo và phân tích 4 loại bản tin `HELLO`, `MSG`, `FILE`, `BYE`; cài đặt `recv_line()` và `recv_exact()`. |
| `src/peers.py` | Bảng `PeerTable` lưu người dùng đang online, tự xóa quá hạn sau 10 giây và giữ thứ tự cho `/chat <số>`. |
| `src/discovery.py` | `DiscoveryManager` giữ 2 socket UDP (`listen_sock`, `send_sock`), phát và nghe gói `HELLO`. |
| `src/chat.py` | `ChatManager` nhận kết nối TCP tới, giữ socket theo từng peer (`conns`), lưu lịch sử (`histories`) và đếm tin chưa đọc (`unread`). |
| `src/filetransfer.py` | `FileTransferManager` tạo luồng và socket TCP riêng khi `/send`, báo tiến độ mỗi 10% và xóa file dở nếu đứt mạng. |
| `src/commands.py` | `CommandDispatcher` phân biệt tin nhắn thường với 8 lệnh bắt đầu bằng dấu `/`. |
| `src/ui.py` | `ConsoleUI` dùng `prompt_toolkit` (`PromptSession` + `patch_stdout()`) và `threading.Lock()` để in không đè dòng đang gõ. |

### 2.3 Mô hình đa luồng

| Luồng | Phụ trách | Điều kiện chờ | Nhiệm vụ |
| --- | --- | --- | --- |
| `Main` | Tấn Long | Đọc phím từ `PromptSession.prompt()` hoặc `sys.stdin.readline()` | Kiểm tra tham số CLI, khởi tạo các lớp quản lý, gọi `CommandDispatcher` xử lý lệnh/tin nhắn và đóng socket khi thoát. |
| `broadcast_loop` | Văn Hoàng Long | `stop_event.wait(3.0)` | Cứ 3 giây gửi một gói UDP `HELLO\|name\|tcp_port\|status` tới địa chỉ broadcast. |
| `listen_loop` | Văn Hoàng Long | `listen_sock.recvfrom(1024)` (timeout `1.0 s`) | Nhận gói `HELLO`, bỏ qua gói của chính mình, cập nhật `PeerTable` và dọn các peer im lặng quá 10 giây. |
| `accept_loop` | Việt Long | `server_sock.accept()` (timeout `1.0 s`) | Nghe kết nối TCP đến `--port`; mỗi kết nối mới tạo một luồng `_recv_loop` riêng. |
| `_recv_loop` (`tcp-recv-*` / `tcp-chat-*`) | Việt Long | `recv_line(conn)` | Đọc lần lượt `MSG`, `FILE`, `BYE`; cập nhật lịch sử chat, đếm tin chưa đọc hoặc giao socket cho `receive_file()`. |
| `file-send-<filename>` | Văn Hoàng Long | Đọc đĩa và `sock.sendall()` | Mở kết nối TCP riêng để truyền file theo từng khối 64 KB mà không chặn luồng chat. |

### 2.4 Đồng bộ dữ liệu và tránh Deadlock

| Thành phần | Khóa / Cờ | Dữ liệu được bảo vệ |
| --- | --- | --- |
| `PeerTable` (`src/peers.py`) | `self.lock` (`threading.Lock`) | `peers` (`dict` các đối tượng `Peer`), `last_order` (thứ tự hiển thị của `/list`) |
| `DiscoveryManager` (`src/discovery.py`) | `self.lock` (`threading.Lock`) | `status` (`online` / `away`), `send_sock` |
| `ChatManager` (`src/chat.py`) | `self.lock` (`threading.Lock`) | `current_peer`, `conns`, `histories`, `unread`, `all_sockets` |
| `ConsoleUI` (`src/ui.py`) | `self.lock` (`threading.Lock`) | Ghi ra `stdout` trong `show_message`, `show_system`, `show_chat`, `show_error`, `show_progress` |
| Toàn chương trình (`lanchat.py`) | `stop_event` (`threading.Event`) | Báo dừng các vòng lặp nền và tiến trình gửi/nhận file khi thoát |

`PeerTable` và `ChatManager` luôn đọc hoặc cập nhật dữ liệu xong bên trong `with self.lock:`, tạo sẵn thông báo rồi nhả khóa trước khi gọi `ui.show_*()` hoặc gửi nhận trên socket. Cách này ngăn vòng lặp khóa chéo giữa khóa dữ liệu và `ConsoleUI.lock`.

---

## 3. Định dạng giao thức và đóng gói dữ liệu trên TCP

TCP truyền dữ liệu như một luồng byte liên tục chứ không tự tách từng thông điệp. Hai gói tin gửi liên tiếp có thể dính vào nhau trong một lần `recv()`, hoặc một gói dài bị tách qua nhiều lần `recv()`. Để phân tách rõ ràng, mọi thông điệp trong `src/protocol.py` đều phân trường bằng dấu `|` và kết thúc phần header/lệnh TCP bằng ký tự `\n`.

| Loại gói | Giao thức | Định dạng trên đường truyền | Ràng buộc dữ liệu |
| --- | --- | --- | --- |
| `HELLO` | `UDP` | `HELLO\|<username>\|<tcp_port>\|<status>` | Đủ 4 trường; `username` không rỗng và không chứa `\|`, `\r`, `\n`; `tcp_port` từ `1` đến `65535`; `status` là `online` hoặc `away`. |
| `MSG` | `TCP` | `MSG\|<sender>\|<utf-8 text>\n` | Ít nhất 3 phần tử sau `split("\|")`; nội dung không chứa `\r` hoặc `\n`, giữ nguyên dấu `\|` nhờ `"\|".join(parts[2:])`. |
| `FILE` | `TCP` | `FILE\|<sender>\|<filename>\|<size>\n<raw bytes>` | Header đủ 4 trường với `size >= 0`; ngay sau dấu `\n` là đúng `size` byte nhị phân của tập tin. |
| `BYE` | `TCP` | `BYE\|<username>\n` | Đủ 2 trường; báo đối phương đóng phiên chat khi dùng `/leave` hoặc thoát chương trình. |

Để đọc đúng ranh giới gói tin mà không làm hỏng dữ liệu file, `src/protocol.py` cài đặt hai hàm đọc riêng:

1. `recv_line(sock, max_bytes=4096)` đọc từng byte một (`sock.recv(1)`) cho tới khi gặp `\n`, bỏ ký tự `\r` ở cuối và giới hạn tối đa 4096 byte. Vì dừng ngay tại `\n`, các byte nhị phân của gói `FILE` nằm ngay phía sau vẫn nằm nguyên trong bộ đệm socket.
2. `recv_exact(sock, length)` gọi `sock.recv(length - len(data))` trong vòng lặp cho tới khi nhận đủ đúng `length` byte. Nếu kết nối bị đóng sớm (`recv()` trả về `b""`), hàm ném `EOFError("connection closed early")`.

### Ví dụ một phiên chạy thực tế

```text
$ python lanchat.py --name Quan --port 5001
[*] Listening on TCP port 5001
[*] Broadcasting presence on UDP port 9999
[*] Minh (192.168.1.12) is now online
> /list
  1. Minh         (192.168.1.12)  online
> /chat 1
[*] Chatting with Minh (192.168.1.12:5002)
> Minh oi, gui slide nha
[Quan] Minh oi, gui slide nha
[Minh] Ok doi chut!
> /send "demo_slides.pdf"
[*] Sending demo_slides.pdf ... 10%
...
[*] Sending demo_slides.pdf ... 100%  Done.
> /quit
[*] Bye!
```

---

## 4. Chi tiết cài đặt các phân hệ

### 4.1 Tìm kiếm người dùng và trạng thái qua UDP (Văn Hoàng Long)

`DiscoveryManager` trong `src/discovery.py` tạo 2 socket UDP riêng ngay trong `__init__` để báo lỗi sớm nếu xung đột cổng. Socket nghe (`listen_sock`) đặt `SO_REUSEADDR = 1` (kèm `SO_REUSEPORT = 1` nếu hệ điều hành hỗ trợ) trước khi gọi `bind(("", 9999))`, giúp mở được nhiều cửa sổ LanChat trên cùng một máy tính. Timeout của `listen_sock` là `1.0` giây để vòng lặp `listen_loop()` kiểm tra danh sách peer hết hạn và cờ `stop_event` mỗi giây, đồng thời bắt bỏ qua `ConnectionResetError` (`WinError 10054` trên Windows khi gặp gói ICMP Port Unreachable).

Socket gửi (`send_sock`) được bảo vệ bằng `self.lock` vì cả luồng nền `broadcast_loop` (chu kỳ `3.0` giây) và lệnh `/status <online|away>` từ luồng chính đều gọi `send_presence()`. Khi chạy offline không có mạng LAN/Wi-Fi, người dùng truyền `--bcast 127.255.255.255`.

Ở phía lưu trữ (`src/peers.py`), `_handle_packet()` bỏ qua gói `HELLO` do chính mình phát (`username == self.name and tcp_port == self.tcp_port`). `PeerTable` lưu các peer theo tên viết thường, tự phát thông báo khi có người mới (`is now online`), đổi trạng thái (`is now away`/`online`) hoặc im lặng từ `10.0` giây trở lên (`went offline`), và lưu `last_order` mỗi lần `/list` để `/chat <số>` khớp với dòng người dùng vừa xem.

### 4.2 Chat TCP nhiều người, tin chưa đọc và lịch sử (Việt Long)

`ChatManager` (`src/chat.py`) mở `server_sock` lắng nghe kết nối TCP trên cổng `--port` (`listen(16)`, timeout `1.0` giây). Khi người dùng gõ `/chat <tên|số>`, hàm `open_chat()` tìm peer qua `DiscoveryManager.get_peer()`, rồi kiểm tra trong `self.conns`. Nếu đã có socket nối sẵn với peer đó, chương trình chỉ đổi `current_peer` mà không mở kết nối thừa; nếu chưa có thì gọi `connect()` (timeout `5.0` giây) và khởi chạy luồng `_recv_loop`.

Mọi tin nhắn `MSG` đến đều được lưu vào `histories[key]`. Nếu người dùng chưa mở chat với ai (`current_peer is None`) hoặc đang xem đúng cuộc trò chuyện với người gửi, tin nhắn được in thẳng ra màn hình dưới dạng `[sender] text`. Nếu đang chat với người khác, `unread[key]` tăng lên 1 và màn hình chỉ hiện thông báo `[*] New message from <sender> (<N> unread). Type /chat <sender> to view.` để tránh trộn lẫn nội dung giữa hai người. Khi chuyển `/chat` sang người đó, bộ đếm `unread[key]` về `0` và toàn bộ lịch sử được in lại.

Khi gõ `/leave`, chương trình gửi `BYE|<name>\n` rồi gọi `_close_sock()` thực hiện `sock.shutdown(SHUT_RDWR)` trước `sock.close()`, đánh thức ngay luồng đang chờ ở `recv_line()`. Nếu đối phương tắt đột ngột không gửi `BYE`, `EOFError` hoặc `OSError` được bắt để dọn socket và báo `<peer> disconnected.`. Trong `send_message()`, `build_msg()` kiểm tra nội dung trước khi `sendall()`, nên tin nhắn chứa `\n` chỉ bị từ chối tại chỗ mà không làm rớt kết nối TCP đang dùng.

### 4.3 Truyền file TCP không chặn chat (Văn Hoàng Long)

`FileTransferManager` (`src/filetransfer.py`) dùng một kết nối TCP riêng cho mỗi lần `/send` để việc truyền file dung lượng lớn không làm nghẽn tin nhắn chat. Phía gửi kiểm tra `os.path.isfile(filepath)` và tạo dòng header `FILE|<sender>|<filename>|<size>\n` ngay trên luồng gọi nhằm báo lỗi ngay nếu đường dẫn sai, sau đó mới mở luồng nền `file-send-<filename>`. Luồng này kết nối TCP tới `(peer.ip, peer.tcp_port)`, gửi header rồi đọc và gửi từng khối `64 KB`, in tiến độ mỗi `10%` cho tới `100%  Done.` (kể cả file rỗng `0` byte).

Ở phía nhận, khi `_recv_loop()` đọc được header loại `FILE`, nó chuyển socket sang `receive_file()`. Tên file được lọc qua `os.path.basename(header["filename"].replace("\\", "/"))` và chặn `.` hoặc `..` để tránh ghi ra ngoài thư mục `downloads/`. Dữ liệu được nhận từng khối tối đa `64 KB` qua `recv_exact()` và ghi vào file mở bằng `with open(save_path, "wb") as f:`. Nếu đứt kết nối giữa chừng hoặc `stop_event` được bật, khối `with` đóng file descriptor trước khi `os.remove(save_path)` xóa file dở trong khối `except`, tránh lỗi `PermissionError` trên Windows.

### 4.4 Giao diện Console, điều phối lệnh và vòng đời chương trình (Tấn Long)

`ConsoleUI` (`src/ui.py`) giải quyết tình trạng luồng nền in đè lên dòng lệnh người dùng đang gõ dở bằng `prompt_toolkit.PromptSession` chạy trong `with patch_stdout():`. Mọi hàm xuất màn hình (`show_message`, `show_system`, `show_chat`, `show_error`, `show_progress`) đều đi qua `self.lock` để các luồng không in xen kẽ ký tự. Khi luồng nền in thông báo, `patch_stdout()` tạm xóa dòng prompt, in thông báo mới phía trên rồi vẽ lại dòng `> ` kèm đúng phần chữ người dùng đang gõ. Hàm `_get_session()` kiểm tra `isatty()` trước khi tạo `PromptSession()` (và chuyển sang `sys.stdin.readline()` khi chạy qua pipe hoặc `pytest`) để tránh lỗi `NoConsoleScreenBufferError`.

`CommandDispatcher` (`src/commands.py`) gửi thẳng các dòng không bắt đầu bằng `/` qua `chat.send_message()`, và rẽ nhánh 8 lệnh `/list`, `/chat`, `/send` (có `arg.strip("\"'")` để bỏ dấu nháy quanh đường dẫn kéo-thả trên Windows), `/leave`, `/status`, `/help`, `/quit`. Ở `lanchat.py`, `parse_args()` kiểm tra tên không rỗng và không chứa `|`, `\r`, `\n`, kiểm tra cổng nằm trong `1..65535`, khởi tạo socket trước khi bật 3 luồng nền (`daemon=True`), và đặt toàn bộ thao tác dừng (`ui.stop()`, `stop_event.set()`, `chat.shutdown()`, `discovery.shutdown()`) trong khối `finally:` để thoát gọn khi `/quit` hoặc `Ctrl+C`.

---

## 5. Phân tích gói tin bằng Wireshark

Nhóm bắt gói tin trên giao diện `Adapter for loopback traffic capture` (`Npcap Loopback Adapter`) với 2 tiến trình `Alice` (`--port 5001`) và `Bob` (`--port 5002`) chạy cùng `--bcast 127.255.255.255`. Chi tiết các bước bắt gói được ghi trong [docs/wireshark/udp_broadcast_analysis.md](../wireshark/udp_broadcast_analysis.md) và [docs/wireshark/tcp_handshake_analysis.md](../wireshark/tcp_handshake_analysis.md).

### 5.1 Gói UDP Broadcast Discovery (`udp.port == 9999`)

Ở Frame `367474`, gói tin đi từ `127.0.0.1:52133` tới `127.255.255.255:9999` với kích thước khung `55 bytes`, phần dữ liệu UDP dài `23 bytes` mang chuỗi UTF-8 `HELLO|Alice|5001|online`. Các gói `online` của Alice (`52133`) xuất hiện đều đặn mỗi `~3.0 s` tại các thời điểm `8.770 s`, `11.777 s`, `14.780 s`, `17.788 s`, `20.790 s` và `23.801 s`. Khi Alice gõ `/status away`, `DiscoveryManager.set_status("away")` gọi `send_presence()` ngay lập tức nên gói `Len=21` (`HELLO|Alice|5001|away`) xuất hiện ở mốc `24.866 s` (chỉ sau `~1.07 s` kể từ gói trước) thay vì chờ hết chu kỳ 3 giây. Cùng lúc đó, `Bob` (`52536`) gửi đều đặn gói `Len=21` (`HELLO|Bob|5002|online`).

![Gói tin UDP Broadcast Discovery trong Wireshark](../wireshark/udp_broadcast_hello.png)

### 5.2 Bắt tay 3 bước TCP và truyền tin nhắn (`tcp.port == 5002`)

Ba frame đầu (`193134` đến `193136`) thể hiện rõ quá trình bắt tay 3 bước giữa cổng tạm `61839` của Alice và cổng nghe `5002` của Bob khi Alice gọi `/chat Bob`:

1. Frame `193134`: `61839 -> 5002` gửi cờ `[SYN]` (`Seq=0`, `Win=65535`, `MSS=65495`, `WS=256`, `SACK_PERM`).
2. Frame `193135`: `5002 -> 61839` trả `[SYN, ACK]` (`Seq=0`, `Ack=1`).
3. Frame `193136`: `61839 -> 5002` gửi `[ACK]` (`Seq=1`, `Ack=1`), hoàn tất kết nối `ESTABLISHED`.

Khi Alice gửi tin nhắn `hello`, Frame `196382` (`[PSH, ACK]`, `Len=16`) mang payload `MSG|Alice|hello\n` và được Bob xác nhận ở Frame `196383` với `Ack=17` (`1 + 16`). Ở chiều ngược lại, Frame `283569` từ Bob (`Len=11`) được Alice xác nhận ở Frame `283572` với `Ack=12` (`1 + 11`). Do `ChatManager` giữ kết nối trong `conns`, các tin nhắn sau không phải bắt tay lại. (Ảnh chụp được lấy ngay trong lúc chat, trước khi gõ `/leave` nên chưa có cặp `[FIN, ACK]` đóng kết nối.)

![Bắt tay 3 bước TCP và gói MSG trong Wireshark](../wireshark/tcp_three_way_handshake.png)

---

## 6. Các lỗi gặp phải và cách xử lý

Bảng dưới đây tổng hợp các vấn đề thực tế nhóm gặp khi lập trình và ghép nối (chi tiết trong [docs/problems_log.md](../problems_log.md)):

| Phân hệ | Vấn đề gặp phải | Nguyên nhân | Cách xử lý |
| --- | --- | --- | --- |
| Discovery (Hoàng Long) | Mở nhiều cửa sổ trên 1 máy bị lỗi `Address already in use` ở UDP `9999`. | Mặc định socket UDP không cho nhiều tiến trình bind cùng cổng. | Bật `SO_REUSEADDR = 1` (và `SO_REUSEPORT = 1` nếu có) trước khi `bind(("", 9999))`. |
| Discovery (Hoàng Long) | Windows văng `WinError 10054` trên UDP; máy offline không gửi tới `255.255.255.255` được. | Windows đổi ICMP Port Unreachable thành `ConnectionResetError` khi `recvfrom()`, và loopback cần broadcast riêng. | Bắt bỏ qua `ConnectionResetError` trong `listen_loop()` và hỗ trợ `--bcast 127.255.255.255`. |
| File Transfer (Hoàng Long) | Dùng `recv(4096)` đọc header `FILE` làm nuốt mất phần đầu dữ liệu file. | TCP là dòng byte liền mạch, 1 lần `recv()` có thể đọc vượt quá dấu `\n`. | Viết `recv_line()` đọc từng byte tới `\n`, sau đó dùng `recv_exact()` đọc đúng `size` byte theo khối 64 KB. |
| File Transfer (Hoàng Long) | Xóa file dở trên Windows khi rớt mạng bị `PermissionError`. | Windows khóa không cho xóa tập tin khi handle chưa đóng. | Mở file bằng `with open(save_path, "wb") as f:` để tự đóng handle trước khi gọi `os.remove(save_path)` trong `except`. |
| TCP Chat (Việt Long) | Chuyển `/chat` sang người mới làm ngắt kết nối cũ và mất tin nhắn nền. | Bản đầu đóng socket cũ mỗi lần đổi người chat. | Lưu các socket mở trong `ChatManager.conns` cùng `histories` và `unread`. |
| TCP Chat (Việt Long) | Luồng `recv()` bị kẹt không thoát khi gọi `shutdown()` hoặc `/leave`. | Gọi `close()` từ luồng khác không đánh thức luồng đang chặn ở `recv()`. | Viết `_close_sock()` gọi `sock.shutdown(SHUT_RDWR)` trước `sock.close()`. |
| TCP Chat (Việt Long) | Gửi tin chứa `\n` làm văng kết nối TCP đang khỏe. | Kiểm tra `build_msg()` cùng khối `try` với `sendall()` làm `ValueError` bị xử lý nhầm như lỗi mạng. | Kiểm tra `build_msg()` trước khi `sendall()` để chỉ báo lỗi nhập liệu. |
| Đa luồng (Cả nhóm) | Nguy cơ deadlock giữa khóa dữ liệu và khóa màn hình. | Gọi `ui.show_*()` khi đang giữ `PeerTable.lock` hoặc `ChatManager.lock`. | Lấy bản sao dữ liệu và tạo chuỗi thông báo trong `with self.lock:`, nhả khóa rồi mới gọi `ui.show_*()`. |
| Console UI (Tấn Long) | Luồng nền in tin nhắn làm vỡ chữ đang gõ dở; hai luồng in xen kẽ nhau. | `input()` chặn luồng và ghi trực tiếp vào `stdout` không có khóa. | Dùng `prompt_toolkit` (`PromptSession` + `patch_stdout()`) và `ConsoleUI.lock` cho mọi hàm `show_*()`. |
| Console UI (Tấn Long) | Khởi tạo `PromptSession()` khi chạy test bị `NoConsoleScreenBufferError`; `/send "..."` không mở được file. | `Win32Output` đòi buffer console khi tạo `PromptSession`; kéo-thả file trên Windows kèm dấu nháy kép. | Tạo `PromptSession` trong `_get_session()` chỉ khi `isatty()` đúng (fallback `stdin.readline()`) và dùng `arg.strip("\"'")` ở `/send`. |

---

## 7. Kết quả kiểm thử

### 7.1 Kiểm thử tự động (`python -m pytest -v`)

Chạy trên Windows (Python 3.14.2, pytest 9.2.0), toàn bộ 24 bài test trên 5 module đều pass (0 lỗi):

| File kiểm thử | Phụ trách | Phạm vi kiểm tra | Kết quả |
| --- | --- | --- | --- |
| `tests/test_protocol.py` | Việt Long | `recv_exact`, `recv_line`, `HELLO`/`MSG`/`FILE`/`BYE`, giữ nguyên `\|`, từ chối gói sai định dạng | 8 passed |
| `tests/test_discovery.py` | Văn Hoàng Long | Thông báo/tìm kiếm/timeout của `PeerTable`, UDP discovery nội bộ, `/status away`, bỏ qua gói lỗi và gói tự gửi | 3 passed |
| `tests/test_filetransfer.py` | Văn Hoàng Long | Toàn vẹn dữ liệu & tiến độ gửi file, xóa file dở khi đứt kết nối, chat song song khi gửi file 1 MB, lỗi thiếu file | 4 passed |
| `tests/test_chat.py` | Việt Long | Chat 2 chiều, `/chat <số>` và `/leave`, đếm `unread` nhiều peer & phát lại lịch sử, peer offline và đứt kết nối đột ngột | 4 passed |
| `tests/test_ui_and_commands.py` | Tấn Long | Format và khóa luồng `ConsoleUI`, gõ dở câu khi có tin đến (`create_pipe_input` + `patch_stdout`), exception guard, `CommandDispatcher`, `parse_args()` | 5 passed |
| **Tổng cộng** | | | **24 passed (0 failed)** |

### 7.2 Kiểm thử nhiều tiến trình và chạy 2 máy qua Wi-Fi

Nhóm đã kiểm thử tích hợp trên 1 máy với 3 cửa sổ (`Alice :5001`, `Bob :5002`, `Charlie :5003`, `--bcast 127.255.255.255`) qua đầy đủ các tình huống: nhận nhau sau 3 giây, đổi `/status away`/`online`, tự xóa sau 10 giây khi thoát, bỏ qua gói UDP rác, `/chat` theo số thứ tự, thông báo `(N unread)` và in lại lịch sử, gửi file 2 MB song song chat đạt `100%  Done.`, xử lý lỗi thiếu file/sai lệnh/sai tham số, và thoát sạch bằng `/quit` / `Ctrl+C` (`[*] Bye!`).

Ngoài ra, nhóm cũng chạy thử giữa 2 laptop qua Wi-Fi/LAN (sau khi cho phép Python qua Windows Defender Firewall với UDP `9999` và TCP `5000`). Hai máy tìm thấy nhau bình thường, chat hai chiều, đổi trạng thái, gửi file vào `downloads/` và thoát kết nối không treo luồng. Chi tiết danh sách kịch bản được lưu tại [tests/manual_test_plan.md](../../tests/manual_test_plan.md) và [docs/TEST_REPORT.md](../TEST_REPORT.md).

---

## 8. Đánh giá và hạn chế hiện tại

Chương trình hiện đáp ứng đủ các yêu cầu của đồ án: tự động phát hiện và cập nhật trạng thái trong LAN bằng UDP, chat nhiều người kèm đếm tin chưa đọc bằng TCP, gửi file ở luồng nền có phần trăm tiến độ và xóa file dở khi đứt mạng, giữ nguyên dòng đang gõ trên console, kèm 2 ảnh bắt gói Wireshark và bộ 24 test tự động pass 100%.

Để giữ mã nguồn gọn gàng và dễ theo dõi khi demo, phiên bản hiện tại còn một số giới hạn đã biết:

1. Dữ liệu `MSG` và `FILE` truyền dạng bản rõ (plaintext) trên TCP, chưa mã hóa TLS.
2. Trong `src/filetransfer.py`, nếu nhận hai lần cùng một tên file, file sau sẽ ghi đè vào `downloads/<filename>` thay vì tự đổi tên.
3. Khi chạy trên máy không có kết nối Wi-Fi/LAN, người dùng cần truyền `--bcast 127.255.255.255` thay vì tự động chuyển địa chỉ broadcast.
4. Trong `DiscoveryManager.send_presence()`, lệnh `self.ui.show_error()` khi gửi UDP thất bại vẫn nằm trong `with self.lock:` (chỉ xảy ra lúc lỗi mạng chứ không ảnh hưởng trong luồng chạy bình thường).
