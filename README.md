# LanChat_Socket

Ứng dụng chat và gửi file trong mạng LAN bằng TCP và UDP socket.

Bảng phân công: https://docs.google.com/spreadsheets/d/1IUAqrbKoEsvIc_ZtWqKxLuW6w0Uj1RhQaFVPZI3UtnI/edit?gid=2068491698#gid=2068491698

## Thành viên nhóm

| Họ và tên | MSSV | Phụ trách |
| --- | --- | --- |
| **Nguyễn Văn Hoàng Long** | `25120095` | Tìm kiếm người dùng UDP (`src/discovery.py`, `src/peers.py`, `src/config.py`) & Truyền file TCP (`src/filetransfer.py`) |
| **Nguyễn Việt Long** | `25120096` | Giao thức đóng gói (`src/protocol.py`) & Chat TCP nhiều người (`src/chat.py`) |
| **Tạ Tấn Long** | `25120097` | Giao diện Console (`src/ui.py`), Điều phối lệnh (`src/commands.py`) & Tích hợp (`lanchat.py`) |

## 1. Cài đặt

Yêu cầu **Python 3.10+**.

```bash
pip install -r requirements.txt
```

## 2. Cách chạy

### Chạy nhiều cửa sổ trên cùng 1 máy
Mở nhiều terminal, mỗi người dùng một tên (`--name`) và cổng TCP (`--port`) khác nhau:

```bash
python lanchat.py --name Quan --port 5001
python lanchat.py --name Minh --port 5002
python lanchat.py --name Lan  --port 5003
```

Nếu máy không có kết nối Wi-Fi/LAN (offline), thêm `--bcast 127.255.255.255`:

```bash
python lanchat.py --name Quan --port 5001 --bcast 127.255.255.255
```

### Chạy trên nhiều máy trong cùng mạng LAN / Wi-Fi
1. Cho phép Python đi qua **Windows Firewall** (UDP port `9999` và TCP port `5000`).
2. Chạy trên mỗi máy:

```bash
python lanchat.py --name Quan
```

## 3. Các lệnh trong ứng dụng

| Lệnh | Chức năng |
| --- | --- |
| `/list` | Xem danh sách người đang online (số thứ tự, tên, IP, trạng thái) |
| `/chat <tên\|số>` | Mở chat với một người đang online |
| `<nội dung bất kỳ>` | Gửi tin nhắn cho người đang chat |
| `/send <đường_dẫn_file>` | Gửi file cho người đang chat (file nhận lưu ở `downloads/`) |
| `/leave` | Đóng cuộc chat hiện tại |
| `/status <online\|away>` | Đổi trạng thái (`online` hoặc `away`) |
| `/help` | Xem hướng dẫn lệnh |
| `/quit` | Thoát chương trình |

## 4. Chạy test

```bash
python -m pytest -v
```

## 5. Tài liệu
- Hướng dẫn ôn thi vấn đáp: [docs/ON_THI_VAN_DAP.md](docs/ON_THI_VAN_DAP.md)
- Báo cáo tổng hợp: [docs/report/FINAL_REPORT.md](docs/report/FINAL_REPORT.md)

