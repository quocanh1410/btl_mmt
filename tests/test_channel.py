"""P3 viết thêm. Bỏ @pytest.mark.todo khi channel.py xong."""
# ==========================================================================================
# KIỂM THỬ KÊNH TRUYỀN (channel.py) – 3 test
#   1. Trễ một chiều đúng bằng RTT/2.
#   2. Tỷ lệ mất gói thực tế xấp xỉ loss_rate đã đặt.
#   3. Cùng seed -> cùng những gói bị mất (kết quả tái lập được).
# Dùng một "đầu nhận giả" (_Sink) chỉ để gom các gói tới nơi, thay cho Sender/Receiver thật.
# ==========================================================================================
import random

import pytest

from tcpfc.channel import Channel
from tcpfc.engine import Simulator
from tcpfc.segment import Segment


class _Sink:
    # Đầu nhận giả: gói nào tới thì cho vào danh sách self.got
    def __init__(self):
        self.got = []

    def on_segment(self, s):
        self.got.append(s)      # đóng vai bên nhận

    def on_ack(self, a):
        self.got.append(a)      # đóng vai bên gửi


def test_delay_is_half_rtt():
    # Gửi 1 gói với RTT = 0,2 s -> gói phải tới đúng lúc 0,1 s
    sim, sink = Simulator(), _Sink()
    ch = Channel(sim, rtt=0.2, loss_rate=0.0, rng=random.Random(1))   # không mất gói, không băng thông (phát tức thì)
    ch.connect(sink, sink)
    ch.send_to_receiver(Segment(0, 100, 0.0))
    sim.run()
    assert len(sink.got) == 1 and sim.now == pytest.approx(0.1)        # đúng 1 gói tới, vào lúc 0,1 s


def test_loss_rate_approx():
    # Gửi 10 000 gói với loss_rate = 20 % -> khoảng 80 % gói tới nơi (cho phép sai số 77–83 %)
    sim, sink = Simulator(), _Sink()
    ch = Channel(sim, rtt=0.1, loss_rate=0.2, rng=random.Random(42))
    ch.connect(sink, sink)
    for i in range(10000):
        ch.send_to_receiver(Segment(i, 1, 0.0))
    sim.run()
    assert 0.77 < len(sink.got) / 10000 < 0.83


def test_same_seed_reproducible():
    # Chạy 2 lần với cùng seed 7 -> danh sách gói tới nơi phải giống hệt nhau
    def once():
        sim, sink = Simulator(), _Sink()
        ch = Channel(sim, rtt=0.1, loss_rate=0.3, rng=random.Random(7))
        ch.connect(sink, sink)
        for i in range(200):
            ch.send_to_receiver(Segment(i, 1, 0.0))
        sim.run()
        return [s.seq for s in sink.got]        # số thứ tự của các gói đã tới
    assert once() == once()
