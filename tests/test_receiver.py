"""Kiểm thử bên nhận. Phụ trách: Đỗ Hoàng Minh Quân."""
# ==========================================================================================
# KIỂM THỬ BÊN NHẬN (receiver.py) – 4 test, dùng kênh giả và metrics giả
#   1. Nhận gói -> rwnd giảm đúng bằng kích thước gói.
#   2. Bộ đệm đầy, ứng dụng không đọc -> rwnd = 0 (zero window).
#   3. Ứng dụng đọc -> có window update báo cửa sổ ≥ 1 gói.
#   4. Gói đến sai thứ tự được giữ lại và ghép đúng khi gói thiếu tới.
# Bộ đệm mặc định 4380 byte = đúng 3 gói 1460.
# ==========================================================================================
import pytest

from tcpfc.engine import Simulator
from tcpfc.receiver import Receiver
from tcpfc.segment import Segment


class FakeChannel:
    # Kênh giả: không gửi đi đâu, chỉ cất các ACK bên nhận gửi vào danh sách self.acks để kiểm tra
    def __init__(self):
        self.acks = []

    def send_to_sender(self, ack):
        self.acks.append(ack)


class NullMetrics:
    # Metrics giả: gọi hàm gì cũng được và không làm gì cả (để test chỉ tập trung vào Receiver)
    def __getattr__(self, name):
        return lambda *a, **k: None


def make(buf=4380, rate=0.0, interval=0.1, total=100_000):
    # Tạo nhanh một bên nhận để test. rate = 0 nghĩa là ứng dụng KHÔNG đọc
    sim, ch = Simulator(), FakeChannel()
    r = Receiver(sim, ch, NullMetrics(), buffer_size=buf, app_read_rate=rate,
                 app_read_interval=interval, total_bytes=total, mss=1460)
    return sim, ch, r


def test_rwnd_decreases_as_buffer_fills():
    sim, ch, r = make()
    r.on_segment(Segment(0, 1460, 0.0))                                   # nhận 1 gói 1460 byte
    assert ch.acks[-1].ack == 1460 and ch.acks[-1].rwnd == 4380 - 1460    # ACK = 1460; rwnd = 4380 − 1460 = 2920


def test_zero_window_when_full_and_app_not_reading():
    sim, ch, r = make()
    for i in range(3):
        r.on_segment(Segment(i * 1460, 1460, 0.0))   # nhận 3 gói -> bộ đệm 4380 byte đầy
    assert ch.acks[-1].rwnd == 0                     # ACK cuối phải báo rwnd = 0


def test_window_update_after_app_read():
    sim, ch, r = make(rate=14600, interval=0.1)   # đọc 1460 byte mỗi 0.1 s
    for i in range(3):
        r.on_segment(Segment(i * 1460, 1460, 0.0))  # làm đầy bộ đệm -> đã báo rwnd = 0
    r.start()                                       # cho ứng dụng bắt đầu đọc
    sim.run(until=0.15)                             # chạy tới 0,15 s (ứng dụng đã đọc 1 lần lúc 0,1 s)
    assert any(a.is_window_update and a.rwnd >= 1460 for a in ch.acks)   # phải có window update báo ≥ 1 gói


def test_out_of_order_then_fill_gap():
    sim, ch, r = make(buf=10_000)
    r.on_segment(Segment(1460, 1460, 0.0))   # gói THỨ HAI tới trước (gói đầu bị trễ/mất)
    assert ch.acks[-1].ack == 0            # ACK trùng
    r.on_segment(Segment(0, 1460, 0.0))      # gói đầu tới sau
    assert ch.acks[-1].ack == 2920         # lấp chỗ trống
