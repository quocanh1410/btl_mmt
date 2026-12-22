"""Kiểm thử bên gửi, dùng channel/metrics giả. Phụ trách: Lã Quốc Anh."""
# ==========================================================================================
# KIỂM THỬ BÊN GỬI (sender.py) – 4 test, dùng kênh giả và metrics giả
#   1. Không bao giờ gửi vượt rwnd: rwnd = 3 gói -> gửi đúng 3 gói rồi dừng.
#   2. ACK mới -> cửa sổ trượt -> gửi thêm 1 gói.
#   3. rwnd = 0 -> dừng gửi dữ liệu, chỉ gửi probe.
#   4. Không có ACK -> hết RTO -> gửi lại từ byte chưa được ACK (byte 0).
# ==========================================================================================
import pytest

from tcpfc.engine import Simulator
from tcpfc.segment import Ack
from tcpfc.sender import Sender


class FakeChannel:
    # Kênh giả: không gửi đi đâu, chỉ cất các gói bên gửi gửi ra vào self.sent để kiểm tra
    def __init__(self):
        self.sent = []

    def send_to_receiver(self, seg):
        self.sent.append(seg)


class NullMetrics:
    # Metrics giả: nhận mọi lời gọi và không làm gì
    def __getattr__(self, name):
        return lambda *a, **k: None


def make(rwnd=4380, total=100_000, mss=1460):
    # Tạo nhanh một bên gửi để test; rwnd mặc định 4380 = 3 gói
    sim, ch = Simulator(), FakeChannel()
    s = Sender(sim, ch, NullMetrics(), total_bytes=total, mss=mss, rto=1.0, init_rwnd=rwnd)
    return sim, ch, s


def test_never_exceeds_rwnd():
    sim, ch, s = make(rwnd=4380)
    s.start()
    assert s.in_flight <= 4380          # đang bay không vượt rwnd
    assert len(ch.sent) == 3            # đúng 3 gói được gửi


def test_ack_slides_window():
    sim, ch, s = make(rwnd=4380)
    s.start()                                           # gửi 3 gói
    s.on_ack(Ack(ack=1460, rwnd=4380, sent_at=0.0))     # ACK báo gói đầu đã tới
    assert s.snd_una == 1460 and s.in_flight <= 4380 and len(ch.sent) == 4   # cửa sổ trượt 1 gói -> gửi thêm gói thứ 4


def test_zero_window_stops_and_probes():
    sim, ch, s = make(rwnd=4380)
    s.start()
    s.on_ack(Ack(ack=4380, rwnd=0, sent_at=0.0))   # ACK cả 3 gói nhưng báo rwnd = 0
    n = len(ch.sent)                               # số gói đã gửi tới lúc này
    sim.run(until=5.0)                             # chạy 5 giây
    probes = [x for x in ch.sent[n:] if x.is_probe]
    assert probes, "phải gửi window probe khi rwnd = 0"
    assert all(x.is_probe or x.is_retx for x in ch.sent[n:])   # sau đó KHÔNG được gửi dữ liệu mới, chỉ probe


def test_timeout_retransmits_from_snd_una():
    sim, ch, s = make(rwnd=4380)
    s.start()
    sim.run(until=1.5)   # không có ACK -> RTO
    retx = [x for x in ch.sent if x.is_retx]
    assert retx and retx[0].seq == 0      # có gói gửi lại, và gói gửi lại đầu tiên bắt đầu từ byte 0 (snd_una)
