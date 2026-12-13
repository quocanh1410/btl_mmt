"""Client TCP gửi liên tục (chạy trên MÁY GỬI).

Ví dụ:
    python fast_client.py --host 192.168.1.20 --port 5000 --bytes 2000000

Client gửi nhanh nhất có thể; tốc độ thực tế sẽ bị giới hạn bởi rwnd mà server quảng bá.
"""
# ==========================================================================================
# CHƯƠNG TRÌNH NÀY LÀM GÌ?  (demo TCP THẬT, không phải mô phỏng)
# ------------------------------------------------------------------------------------------
# Kết nối tới slow_server.py và đẩy dữ liệu nhanh nhất có thể.
# Chương trình KHÔNG tự giới hạn tốc độ: chính TCP của hệ điều hành sẽ làm chậm nó lại khi
# server báo rwnd nhỏ hoặc rwnd = 0. Khi đó lệnh sendall() bị "kẹt" (chờ) – đó là flow control.
# Mở Wireshark trên máy này sẽ thấy TCP ZeroWindow / ZeroWindowProbe / Window Update.
# ==========================================================================================
import argparse      # đọc tham số dòng lệnh (--host, --port, …)
import socket        # thư viện mạng chuẩn của Python
import time          # đo thời gian


def main() -> None:
    # Khai báo các tham số dòng lệnh
    ap = argparse.ArgumentParser(description="Client TCP gửi liên tục")
    ap.add_argument("--host", required=True, help="IP của máy chạy slow_server.py")
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--bytes", type=int, default=2_000_000, help="tổng số byte cần gửi")
    ap.add_argument("--chunk", type=int, default=16384, help="mỗi lần gọi send() bao nhiêu byte")
    a = ap.parse_args()                                         # đọc tham số người dùng nhập

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)        # tạo socket TCP (IPv4)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)     # tắt Nagle: gửi ngay, không gom gói nhỏ
    print(f"[client] kết nối {a.host}:{a.port} ...")
    s.connect((a.host, a.port))                                 # bắt tay 3 bước với server
    local = s.getsockname()                                     # địa chỉ, cổng phía client
    print(f"[client] đã kết nối từ {local[0]}:{local[1]} | gửi {a.bytes} B")

    payload = bytes(range(256)) * (a.chunk // 256 + 1)          # tạo dữ liệu mẫu (các byte 0..255 lặp lại)
    payload = payload[: a.chunk]                                # cắt đúng kích thước một lần gửi
    sent = 0                                                    # đếm số byte đã đẩy vào socket
    t0 = time.time()                                            # mốc bắt đầu
    last_print = 0.0
    while sent < a.bytes:                                       # còn dữ liệu thì gửi tiếp
        n = min(a.chunk, a.bytes - sent)                        # lần này gửi bao nhiêu byte
        s.sendall(payload[:n])          # bị chặn khi bộ đệm gửi đầy (do rwnd = 0)
        sent += n
        t = time.time() - t0
        if t - last_print >= 1.0:                               # mỗi giây in tiến độ một lần
            print(f"[client] t={t:6.1f}s  đã đẩy vào socket {sent/1024:9.1f} KB")
            last_print = t
    s.shutdown(socket.SHUT_WR)          # báo hết dữ liệu (FIN)
    s.recv(1)                           # chờ server đóng -> mọi byte đã được đọc
    dt = time.time() - t0                                       # tổng thời gian
    print(f"[client] xong: {sent} B trong {dt:.2f}s -> goodput ≈ {sent/dt/1024:.1f} KB/s")
    s.close()                                                   # đóng kết nối


if __name__ == "__main__":
    main()   # chỉ chạy main() khi file được chạy trực tiếp (python fast_client.py …)
