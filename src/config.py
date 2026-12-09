"""Các hằng số cấu hình mạng dùng chung cho LanChat."""

# Cấu hình UDP tìm kiếm người dùng (Peer Discovery)
DEFAULT_UDP_PORT = 9999
DEFAULT_TCP_PORT = 5000
DEFAULT_BROADCAST_ADDR = "255.255.255.255"

BROADCAST_INTERVAL = 3.0   # Phát gói HELLO mỗi 3 giây
PEER_TIMEOUT = 10.0        # Quá 10 giây không thấy HELLO thì coi là offline
UDP_BUFFER_SIZE = 1024

# Cấu hình TCP chat và truyền file
DOWNLOADS_DIR = "downloads"
FILE_CHUNK_SIZE = 65536    # Đọc/gửi file theo từng khối 64 KB
CONNECT_TIMEOUT = 5.0      # Timeout khi mở kết nối TCP (giây)
MAX_LINE_BYTES = 4096      # Độ dài tối đa của 1 dòng header/tin nhắn
