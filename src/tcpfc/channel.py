"""Kênh truyền giữa bên gửi và bên nhận. Phụ trách: Lê Minh Tiến.

Giả định (ghi vào báo cáo):
- Trễ một chiều = RTT/2, đối xứng; jitter tùy chọn (phân bố đều [-jitter, +jitter]).
  Khi jitter = 0 kênh giữ nguyên thứ tự gói; khi jitter > 0 gói có thể đến sai thứ tự.
- Mất gói độc lập (Bernoulli) với xác suất loss_rate; có thể áp dụng cho cả ACK.
- Băng thông liên kết bandwidth (bit/s) mỗi chiều: mỗi gói chiếm thời gian phát
  (kích thước + 40 byte header) · 8 / bandwidth; gói sau chờ gói trước phát xong (hàng đợi FIFO
  không giới hạn, KHÔNG mất gói do tràn hàng đợi – đề flow control, không mô hình nghẽn).
  bandwidth = None -> băng thông vô hạn, chỉ còn trễ lan truyền.
- Mọi số ngẫu nhiên lấy từ self.rng (đã gieo seed) -> cùng seed cho cùng kết quả.
"""
# ==========================================================================================
# FILE NÀY LÀM GÌ?  –  "ĐƯỜNG ỐNG" GIỮA HAI BÊN
# ------------------------------------------------------------------------------------------
# Mỗi khi có gói đi vào kênh (dữ liệu hoặc ACK), kênh làm 3 bước:
#   1. Tính THỜI GIAN PHÁT theo băng thông. Liên kết 10 Mbit/s phát một gói 1500 byte mất
#      1500 × 8 / 10 000 000 = 1,2 ms. Gói sau phải chờ gói trước phát xong (xếp hàng).
#   2. TUNG XÚC XẮC xem gói có bị mất không (xác suất loss_rate, ví dụ 0,01 = 1 %).
#   3. Nếu không mất: GHI HẸN giao gói cho bên kia sau (thời gian phát + RTT/2).
#      Với RTT = 100 ms, mỗi chiều mất 50 ms.
#
# Kênh có 2 chiều độc lập: "data" (gửi -> nhận) và "ack" (nhận -> gửi).
# Mọi số ngẫu nhiên lấy từ self.rng đã gieo SEED -> cùng seed thì cùng những gói bị mất.
# ==========================================================================================

from __future__ import annotations

import random                        # thư viện số ngẫu nhiên; đối tượng rng (đã gieo seed) được truyền từ ngoài vào

from .engine import Simulator        # đồng hồ + sổ hẹn
from .segment import Ack, Segment    # 2 loại gói tin


class Channel:
    # --------------------------------------------------------------------------------------
    # Khởi tạo kênh với các tham số của đường truyền.
    # --------------------------------------------------------------------------------------
    def __init__(
        self,
        sim: Simulator,                  # engine dùng chung cho cả hệ thống
        rtt: float,                      # thời gian khứ hồi (giây), ví dụ 0.1 = 100 ms
        loss_rate: float,                # xác suất mất MỖI gói, ví dụ 0.01 = 1 %
        rng: random.Random,              # bộ sinh số ngẫu nhiên đã gieo seed
        loss_on_ack: bool = True,        # True = ACK cũng có thể bị mất như gói dữ liệu
        jitter: float = 0.0,             # độ dao động ngẫu nhiên của trễ (0 = trễ cố định, gói đến đúng thứ tự)
        metrics=None,                    # nơi ghi sự kiện "data_lost", "ack_lost"
        bandwidth: float | None = None,  # băng thông liên kết (bit/s), ví dụ 1e7 = 10 Mbit/s; None = vô hạn
        header_bytes: int = 40,          # 20 byte header IP + 20 byte header TCP, cộng vào kích thước mỗi gói
    ) -> None:
        if rtt <= 0:
            raise ValueError("rtt phải > 0")                  # RTT phải dương
        if not 0.0 <= loss_rate < 1.0:
            raise ValueError("loss_rate phải trong [0, 1)")    # mất 100 % thì không gói nào tới nơi -> không bao giờ xong
        # Lưu các tham số lại để các hàm bên dưới dùng
        self.sim = sim
        self.rtt = rtt
        self.loss_rate = loss_rate
        self.rng = rng
        self.loss_on_ack = loss_on_ack
        self.jitter = jitter
        self.metrics = metrics
        self.bandwidth = bandwidth
        self.header_bytes = header_bytes
        self._free_at = {"data": 0.0, "ack": 0.0}   # thời điểm liên kết mỗi chiều rảnh
        self.sender = None                           # bên gửi – sẽ gắn ở connect()
        self.receiver = None                         # bên nhận – sẽ gắn ở connect()

    # --------------------------------------------------------------------------------------
    # connect – nối hai đầu ống. Phải gọi sau khi đã tạo xong Sender và Receiver
    # (vì Sender/Receiver cũng cần biết kênh khi được tạo -> "con gà – quả trứng").
    # --------------------------------------------------------------------------------------
    def connect(self, sender, receiver) -> None:
        self.sender = sender
        self.receiver = receiver

    # --------------------------------------------------------------------------------------
    # _one_way_delay – TRỄ LAN TRUYỀN MỘT CHIỀU = RTT / 2 (cộng jitter nếu có).
    # Ví dụ RTT = 0,1 s -> 0,05 s.
    # --------------------------------------------------------------------------------------
    def _one_way_delay(self) -> float:
        d = self.rtt / 2                                       # đi và về đối xứng -> mỗi chiều một nửa RTT
        if self.jitter > 0:
            d += self.rng.uniform(-self.jitter, self.jitter)   # cộng dao động ngẫu nhiên trong [-jitter, +jitter]
        return max(d, 0.0)                                     # trễ không được âm

    # --------------------------------------------------------------------------------------
    # _tx_delay – THỜI GIAN CHỜ PHÁT + THỜI GIAN PHÁT một gói trên liên kết.
    # Liên kết như một cái cửa chỉ lọt 1 gói mỗi lúc: gói tới khi cửa đang bận phải xếp hàng.
    # Ví dụ 10 Mbit/s, gói 1460 + 40 = 1500 byte -> phát mất 1,2 ms.
    # --------------------------------------------------------------------------------------
    def _tx_delay(self, direction: str, payload: int) -> float:
        """Thời gian chờ phát + phát gói trên liên kết (0 nếu băng thông vô hạn)."""
        if not self.bandwidth:
            return 0.0                                                     # băng thông vô hạn: phát tức thì
        start = max(self.sim.now, self._free_at[direction])               # bắt đầu phát khi liên kết rảnh (gói trước phát xong)
        done = start + (payload + self.header_bytes) * 8 / self.bandwidth  # phát xong = bắt đầu + (số bit / tốc độ)
        self._free_at[direction] = done                                    # liên kết bận cho tới thời điểm 'done'
        return done - self.sim.now                                         # tổng thời gian tính từ bây giờ (chờ + phát)

    # --------------------------------------------------------------------------------------
    # _is_lost – TUNG XÚC XẮC: rng.random() cho một số ngẫu nhiên trong [0, 1).
    # Nếu số đó < loss_rate thì gói coi như mất. Ví dụ loss_rate = 0,02 -> trung bình 2/100 gói mất.
    # --------------------------------------------------------------------------------------
    def _is_lost(self, apply_loss: bool) -> bool:
        return apply_loss and self.loss_rate > 0 and self.rng.random() < self.loss_rate

    def _event(self, name: str) -> None:
        if self.metrics is not None:
            self.metrics.on_event(self.sim.now, name)   # ghi sự kiện (ví dụ "data_lost") để đếm sau này

    # --------------------------------------------------------------------------------------
    # send_to_receiver – BÊN GỬI gọi hàm này để đẩy một gói DỮ LIỆU vào kênh.
    # Kết quả: hoặc gói mất, hoặc bên nhận sẽ nhận được nó sau (thời gian phát + RTT/2).
    # --------------------------------------------------------------------------------------
    def send_to_receiver(self, segment: Segment) -> None:
        tx = self._tx_delay("data", segment.length)   # gói vẫn chiếm liên kết dù sau đó bị mất
        if self._is_lost(True):
            self._event("data_lost")                   # gói mất: ghi nhận, KHÔNG giao cho bên nhận (bên gửi sẽ phải gửi lại)
            return
        self.sim.schedule(tx + self._one_way_delay(), self.receiver.on_segment, segment)  # hẹn: tới giờ thì gọi receiver.on_segment(gói)

    # --------------------------------------------------------------------------------------
    # send_to_sender – BÊN NHẬN gọi hàm này để gửi ACK ngược về bên gửi.
    # --------------------------------------------------------------------------------------
    def send_to_sender(self, ack: Ack) -> None:
        tx = self._tx_delay("ack", 0)                  # ACK không chứa dữ liệu, chỉ có 40 byte header
        if self._is_lost(self.loss_on_ack):
            self._event("ack_lost")                    # ACK mất: bên gửi không bao giờ thấy ACK này
            return
        self.sim.schedule(tx + self._one_way_delay(), self.sender.on_ack, ack)  # hẹn: tới giờ thì gọi sender.on_ack(ACK)
