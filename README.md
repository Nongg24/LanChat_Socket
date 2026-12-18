# LanChat_Socket

Ứng dụng chat và gửi file trong mạng LAN/Wi-Fi bằng Python, dùng **UDP** (tìm người dùng) và **TCP** (chat, gửi file).

Bảng phân công: https://docs.google.com/spreadsheets/d/1IUAqrbKoEsvIc_ZtWqKxLuW6w0Uj1RhQaFVPZI3UtnI/edit?gid=2068491698#gid=2068491698

## Thành viên nhóm

| Họ và tên | MSSV | Phụ trách |
| --- | --- | --- |
| **Nguyễn Văn Hoàng Long** | `25120095` | Tìm người dùng UDP (`src/discovery.py`, `src/peers.py`, `src/config.py`) & Gửi file TCP (`src/filetransfer.py`) |
| **Nguyễn Việt Long** | `25120096` | Giao thức đóng gói (`src/protocol.py`) & Chat TCP nhiều người (`src/chat.py`) |
| **Tạ Tấn Long** | `25120097` | Giao diện Console (`src/ui.py`), Xử lý lệnh (`src/commands.py`) & Tích hợp (`lanchat.py`) |

## 1. Cài đặt

Yêu cầu **Python 3.10+**.

```powershell
python -m pip install -r requirements.txt
```

## 2. Cách chạy

### Chạy nhiều cửa sổ trên cùng 1 máy
Mở 2–3 terminal, mỗi cửa sổ dùng `--name` và `--port` khác nhau:

```powershell
python lanchat.py --name Alice --port 5001
python lanchat.py --name Bob   --port 5002
python lanchat.py --name Charlie --port 5003
```

Nếu máy không có Wi-Fi/LAN (offline) hoặc muốn bắt gói trên Loopback, thêm `--bcast 127.255.255.255`:

```powershell
python lanchat.py --name Alice --port 5001 --bcast 127.255.255.255
python lanchat.py --name Bob   --port 5002 --bcast 127.255.255.255
```

### Chạy trên nhiều máy trong cùng mạng LAN / Wi-Fi
1. Cho phép Python đi qua **Windows Firewall** (mở **UDP 9999** và **TCP 5000**).
2. Chạy trên mỗi máy:

```powershell
python lanchat.py --name Quan
```

> Nếu máy có card mạng ảo (Radmin VPN, VMware) khiến gói broadcast đi nhầm card, truyền thẳng địa chỉ broadcast của Wi-Fi (ví dụ IP `10.44.53.93` thì dùng `--bcast 10.44.53.255`).

## 3. Các lệnh trong ứng dụng

| Lệnh | Chức năng |
| --- | --- |
| `/list` | Xem danh sách người đang online (số thứ tự, tên, IP, trạng thái) |
| `/chat <tên\|số>` | Mở hoặc chuyển sang chat với người đang online |
| `<nội dung bất kỳ>` | Gửi tin nhắn cho người đang chat hiện tại |
| `/send <đường_dẫn_file>` | Gửi file ở luồng riêng (file nhận lưu ở `downloads/`) |
| `/leave` | Đóng cuộc chat hiện tại |
| `/status <online\|away>` | Đổi trạng thái (`online` hoặc `away`) |
| `/help` | Xem hướng dẫn lệnh |
| `/quit` | Thoát chương trình |

## 4. Cách kiểm thử (Test)

### Kiểm thử tự động
```powershell
python -m pytest -v
```

### Kiểm thử thủ công nhanh (2–3 cửa sổ hoặc 2 máy)
1. Đợi ~3 giây rồi gõ `/list` để kiểm tra các máy tự thấy nhau.
2. Gõ `/status away` rồi `/status online`, xem máy kia nhận thông báo ngay.
3. Gõ `/chat <tên|số>` rồi nhắn tin qua lại (thử mở thêm cửa sổ thứ 3 nhắn chen vào để xem báo `unread`).
4. Gõ `/send <tên_file>` (file 2–5 MB), vừa gửi vừa nhắn tin và kiểm tra file trong thư mục `downloads/`.
5. Đang gõ dở tin nhắn (chưa bấm Enter) khi có tin đến để xem dòng đang gõ không bị vỡ.
6. Đóng 1 cửa sổ và đợi ~10 giây xem máy kia báo `went offline`.

## 5. Tài liệu trong `docs/`
- Báo cáo chính (gọn theo đúng mục 7 — Deliverables): [docs/report/FINAL_REPORT.md](docs/report/FINAL_REPORT.md)
- Kiến trúc hệ thống: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- Đặc tả giao thức: [docs/PROTOCOL.md](docs/PROTOCOL.md)
- Phân tích Wireshark: [UDP](docs/wireshark/udp_broadcast_analysis.md) | [TCP](docs/wireshark/tcp_handshake_analysis.md)
- Danh sách lỗi & cách sửa: [docs/problems_log.md](docs/problems_log.md)
- Báo cáo kiểm thử: [docs/TEST_REPORT.md](docs/TEST_REPORT.md)
- Kịch bản demo 10 phút: [docs/report/demo_script_full.md](docs/report/demo_script_full.md)
- Hướng dẫn ôn thi vấn đáp: [docs/ON_THI_VAN_DAP.md](docs/ON_THI_VAN_DAP.md)
