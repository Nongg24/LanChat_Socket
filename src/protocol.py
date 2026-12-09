"""Định dạng gói tin LanChat và các hàm đọc chính xác trên TCP stream."""

from src.config import MAX_LINE_BYTES

HELLO = "HELLO"
MSG = "MSG"
FILE = "FILE"
BYE = "BYE"
VALID_STATUSES = ("online", "away")


def recv_exact(sock, length):
    """Đọc đủ đúng `length` byte từ socket (vì TCP có thể trả về từng mảnh nhỏ)."""
    if length < 0:
        raise ValueError("length must be >= 0")
    data = bytearray()
    while len(data) < length:
        chunk = sock.recv(length - len(data))
        if not chunk:
            raise EOFError("connection closed early")
        data.extend(chunk)
    return bytes(data)


def recv_line(sock, max_bytes=MAX_LINE_BYTES):
    """Đọc từng byte cho tới '\\n' để không đọc lẹm sang dữ liệu file nhị phân phía sau."""
    buf = bytearray()
    while True:
        ch = sock.recv(1)
        if not ch:
            raise EOFError("connection closed")
        if ch == b"\n":
            return bytes(buf).rstrip(b"\r").decode("utf-8")
        buf.extend(ch)
        if len(buf) > max_bytes:
            raise ValueError("line too long")


def _clean(value, name):
    if value is None:
        raise ValueError(f"{name} is required")
    text = str(value).strip()
    if not text or "|" in text or "\r" in text or "\n" in text:
        raise ValueError(f"invalid {name}")
    return text


def build_hello(username, tcp_port, status="online"):
    port = int(tcp_port)
    if not 1 <= port <= 65535:
        raise ValueError("invalid tcp_port")
    st = _clean(status, "status").lower()
    if st not in VALID_STATUSES:
        raise ValueError("status must be online or away")
    return f"{HELLO}|{_clean(username, 'username')}|{port}|{st}"


def build_msg(sender, text):
    if text is None:
        raise ValueError("text is required")
    msg = str(text)
    if "\r" in msg or "\n" in msg:
        raise ValueError("text cannot contain newline")
    return f"{MSG}|{_clean(sender, 'sender')}|{msg}"


def build_file(sender, filename, file_size):
    size = int(file_size)
    if size < 0:
        raise ValueError("invalid file_size")
    return f"{FILE}|{_clean(sender, 'sender')}|{_clean(filename, 'filename')}|{size}"


def build_bye(username):
    return f"{BYE}|{_clean(username, 'username')}"


def parse_message(raw):
    """Phân tích chuỗi/bytes nhận được thành dict theo loại gói tin."""
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8")
    line = raw.rstrip("\r\n")
    if not line:
        raise ValueError("empty message")

    parts = line.split("|")
    kind = parts[0].strip().upper()

    if kind == HELLO and len(parts) == 4:
        port = int(parts[2])
        if not 1 <= port <= 65535:
            raise ValueError("invalid tcp_port")
        status = _clean(parts[3], "status").lower()
        if status not in VALID_STATUSES:
            raise ValueError("invalid status")
        return {"type": HELLO, "username": _clean(parts[1], "username"), "tcp_port": port, "status": status}

    if kind == MSG and len(parts) >= 3:
        # Dùng join để giữ nguyên ký tự '|' nếu có trong nội dung tin nhắn
        return {"type": MSG, "sender": _clean(parts[1], "sender"), "text": "|".join(parts[2:])}

    if kind == FILE and len(parts) == 4:
        size = int(parts[3])
        if size < 0:
            raise ValueError("invalid size")
        return {"type": FILE, "sender": _clean(parts[1], "sender"), "filename": _clean(parts[2], "filename"), "size": size}

    if kind == BYE and len(parts) == 2:
        return {"type": BYE, "username": _clean(parts[1], "username")}

    raise ValueError(f"invalid message: {line}")


def parse_hello(raw):
    msg = parse_message(raw)
    if msg["type"] != HELLO:
        raise ValueError("not HELLO")
    return msg


def parse_msg(raw):
    msg = parse_message(raw)
    if msg["type"] != MSG:
        raise ValueError("not MSG")
    return msg


def parse_file(raw):
    msg = parse_message(raw)
    if msg["type"] != FILE:
        raise ValueError("not FILE")
    return msg


def parse_bye(raw):
    msg = parse_message(raw)
    if msg["type"] != BYE:
        raise ValueError("not BYE")
    return msg
