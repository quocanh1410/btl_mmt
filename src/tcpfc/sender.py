"""Bên gửi TCP (rút gọn, chỉ flow control). Phụ trách: Lã Quốc Anh.

Giả định (ghi vào báo cáo):
- Ứng dụng gửi luôn có sẵn dữ liệu (bulk transfer total_bytes byte).
- Cửa sổ gửi hiệu dụng = min(rwnd, max_wnd); KHÔNG có cwnd (không mô hình congestion control).
- Chỉ gửi segment đủ MSS (trừ segment cuối) -> tránh "silly window" phía gửi.
- Mất gói -> hết RTO -> gửi lại từ snd_una (Go-Back-N). RTO cố định, nhân đôi sau mỗi lần
  timeout liên tiếp (có trần rto_max), trở về giá trị ban đầu khi có ACK mới.
- Persist timer bật khi còn dữ liệu, không có gì đang bay và cửa sổ không đủ cho 1 segment
  (đặc biệt khi rwnd = 0). Mỗi lần hết hạn gửi 1 window probe rồi nhân đôi khoảng chờ (trần persist_max).
- Window probe mô phỏng kiểu Linux: 1 byte cũ (seq = snd_una - 1), không mang dữ liệu mới,
  chỉ để bên nhận trả lời ACK kèm rwnd hiện tại.
"""
# ==========================================================================================
# FILE NÀY LÀM GÌ?  –  BÊN GỬI
# ------------------------------------------------------------------------------------------
# Bên gửi coi toàn bộ dữ liệu (ví dụ 1 MB) là một hàng byte đánh số 0, 1, 2, … và giữ 2 con trỏ:
#
#      đã được ACK  |  đã gửi, chờ ACK (ĐANG BAY)  |  được phép gửi  |  chưa được gửi
#                   ^                              ^
#                snd_una                        snd_nxt
#
#   dữ liệu đang bay = snd_nxt − snd_una
#   LUẬT FLOW CONTROL: dữ liệu đang bay KHÔNG ĐƯỢC VƯỢT rwnd (chỗ trống bên nhận vừa báo).
#
# Bên gửi có 4 việc, mỗi việc là một hàm:
#   1. _try_send   : gửi càng nhiều càng tốt, miễn không vi phạm luật trên.
#   2. on_ack      : nhận ACK -> snd_una tăng (cửa sổ TRƯỢT sang phải) -> cập nhật rwnd -> gửi tiếp.
#   3. _on_rto     : chờ ACK quá RTO (1 s) -> coi như mất gói -> gửi lại từ snd_una (Go-Back-N).
#   4. _on_persist : bị chặn vì rwnd = 0 -> định kỳ gửi PROBE hỏi "còn chỗ chưa?" (1 s, 2 s, 4 s…)
#                    để không bị treo nếu gói báo "có chỗ rồi" của bên nhận bị mất.
#
# Mô hình KHÔNG có cwnd (congestion control) – đề yêu cầu chỉ xét flow control.
# ==========================================================================================

from __future__ import annotations

from .engine import EventHandle, Simulator   # EventHandle = "vé hẹn", dùng để giữ và hủy các timer
from .segment import Ack, Segment


class Sender:
    # --------------------------------------------------------------------------------------
    # Khởi tạo bên gửi. Các tham số lấy từ file cấu hình configs/base.yaml.
    # --------------------------------------------------------------------------------------
    def __init__(
        self,
        sim: Simulator,                     # engine dùng chung
        channel,                            # kênh truyền: gửi gói bằng channel.send_to_receiver(...)
        metrics,                            # nơi ghi số liệu
        total_bytes: int,                   # tổng số byte cần gửi (1 000 000)
        mss: int,                           # kích thước tối đa một gói (1460 byte)
        rto: float,                         # thời gian chờ ACK trước khi coi là mất gói (1 giây)
        init_rwnd: int,                     # rwnd ban đầu – giả định bằng B (như sau bắt tay 3 bước)
        max_wnd: int | None = None,         # giới hạn cửa sổ phía gửi; None = không dùng, cửa sổ chỉ theo rwnd
        persist_init: float | None = None,  # khoảng chờ trước probe đầu tiên; None = bằng RTO (1 s)
        persist_max: float = 60.0,          # khoảng chờ probe tối đa (60 s)
        rto_backoff: bool = True,           # True = sau mỗi lần timeout thì RTO nhân đôi
        rto_max: float = 60.0,              # RTO tối đa (60 s)
    ) -> None:
        # Lưu các tham số
        self.sim = sim
        self.channel = channel
        self.metrics = metrics
        self.total_bytes = total_bytes
        self.mss = mss
        self.rto_base = rto                 # RTO gốc – để trả về khi có ACK mới
        self.rto = rto                      # RTO hiện tại – có thể đã bị nhân đôi sau timeout
        self.rto_backoff = rto_backoff
        self.rto_max = rto_max
        self.max_wnd = max_wnd
        self.persist_init = persist_init if persist_init is not None else rto  # mặc định: probe đầu tiên sau 1 RTO
        self.persist_max = persist_max

        # Trạng thái cửa sổ trượt (đều tính bằng số thứ tự byte)
        self.snd_una = 0      # byte cũ nhất chưa được ACK
        self.snd_nxt = 0      # byte tiếp theo sẽ gửi
        self.snd_max = 0      # byte cao nhất từng gửi (để nhận biết gửi lại)
        self.rwnd = init_rwnd  # cửa sổ bên nhận báo gần nhất (ban đầu = B = 65535)

        # Hai bộ hẹn giờ. Lưu "vé hẹn" để có thể hủy; None = timer đang tắt
        self._rto_timer: EventHandle | None = None       # timer chờ ACK (RTO)
        self._persist_timer: EventHandle | None = None   # persist timer (chờ để gửi probe khi rwnd = 0)
        self._persist_interval = self.persist_init       # khoảng chờ probe hiện tại: 1 s, rồi 2 s, 4 s, …

    # ======================================================================================
    # CÁC THUỘC TÍNH TÍNH SẴN (dùng như biến, không cần dấu ngoặc)
    # ======================================================================================
    # ------------------------------------------------------------------ API
    @property
    def in_flight(self) -> int:
        # DỮ LIỆU ĐANG BAY = đã gửi nhưng chưa được ACK.
        # Ví dụ snd_nxt = 5840, snd_una = 2920 -> 2920 byte (2 gói) đang bay.
        return self.snd_nxt - self.snd_una

    @property
    def done(self) -> bool:
        # Xong khi MỌI byte đã được bên nhận xác nhận.
        return self.snd_una >= self.total_bytes

    @property
    def window(self) -> int:
        # CỬA SỔ GỬI = rwnd (hoặc max_wnd nếu nhỏ hơn). Không có cwnd vì mô hình chỉ xét flow control.
        w = self.rwnd
        if self.max_wnd is not None:
            w = min(w, int(self.max_wnd))
        return w

    # ======================================================================================
    # CÁC HÀM BÊN NGOÀI GỌI
    # ======================================================================================
    def start(self) -> None:
        # simulation.py gọi lúc t = 0: gửi ngay loạt gói đầu tiên (tối đa bằng rwnd ban đầu).
        self._try_send()

    # --------------------------------------------------------------------------------------
    # on_ack – KÊNH GỌI HÀM NÀY KHI MỘT ACK TỚI BÊN GỬI.
    # Ví dụ: snd_una = 0, ACK báo ack = 2920, rwnd = 10000
    #   -> snd_una = 2920 (2 gói đầu đã tới nơi, cửa sổ trượt phải),
    #   -> rwnd = 10000, -> gọi _try_send() để gửi thêm cho tới khi đang bay chạm 10000.
    # --------------------------------------------------------------------------------------
    def on_ack(self, ack: Ack) -> None:
        t = self.sim.now
        if ack.ack < self.snd_una:
            return  # ACK cũ đến trễ: bỏ qua (kể cả rwnd của nó, vì đã lỗi thời)

        if ack.ack > self.snd_una:
            # ACK mới: trượt cửa sổ
            self.snd_una = min(ack.ack, self.total_bytes)   # mép trái cửa sổ nhảy tới byte bên nhận đang chờ
            # sau Go-Back-N, ACK tích lũy có thể vượt snd_nxt (bên nhận đã giữ phần sau)
            self.snd_nxt = max(self.snd_nxt, self.snd_una)  # không gửi lại những byte bên nhận đã có
            self.rto = self.rto_base                        # có tiến triển -> RTO trở về giá trị gốc (1 s)
            self.sim.cancel(self._rto_timer)                # tắt timer RTO cũ (các gói đó đã được ACK)
            self._rto_timer = None
            if self.in_flight > 0:
                self._start_rto()                           # vẫn còn gói đang bay -> bật timer RTO mới cho chúng

        self.rwnd = ack.rwnd                                # CẬP NHẬT CỬA SỔ theo con số bên nhận vừa báo
        self.metrics.on_ack_received(t, ack, self.in_flight)  # ghi lại "dữ liệu đang bay" tại thời điểm này

        if self.done:
            self._stop_timers()                             # mọi byte đã được ACK -> tắt hết timer, kết thúc
            return

        if self.rwnd > 0 and self._persist_timer is not None:
            # Cửa sổ đã mở lại (rwnd > 0) mà persist timer đang chạy -> không cần probe nữa
            self.sim.cancel(self._persist_timer)
            self._persist_timer = None
            self._persist_interval = self.persist_init      # khoảng chờ probe về lại 1 s cho lần bị chặn sau
        self._try_send()                                    # thử gửi thêm với cửa sổ mới

    # ======================================================================================
    # CÁC HÀM NỘI BỘ (tên bắt đầu bằng dấu _ : chỉ dùng bên trong class)
    # ======================================================================================
    # ------------------------------------------------------------ nội bộ
    def _seg_len(self) -> int:
        # Độ dài gói tiếp theo: bình thường 1 MSS (1460). Gói cuối cùng có thể ngắn hơn
        # (ví dụ còn 1000 byte chưa gửi thì gói cuối dài 1000).
        return min(self.mss, self.total_bytes - self.snd_nxt)

    # --------------------------------------------------------------------------------------
    # _try_send – GỬI CÀNG NHIỀU CÀNG TỐT, MIỄN ĐANG BAY + GÓI MỚI ≤ CỬA SỔ.
    # Ví dụ rwnd = 4380 (3 gói): gửi gói #1, #2, #3 rồi dừng vì gói #4 sẽ vượt.
    # Nếu không gửi được gì mà cũng không có gì đang bay (rwnd = 0) -> bật persist timer.
    # --------------------------------------------------------------------------------------
    def _try_send(self) -> None:
        t = self.sim.now
        while self.snd_nxt < self.total_bytes:                  # còn dữ liệu chưa gửi
            length = self._seg_len()                            # độ dài gói sắp gửi
            if self.in_flight + length > self.window:
                break                                           # ★ LUẬT FLOW CONTROL: gửi thêm sẽ vượt cửa sổ -> DỪNG
            seg = Segment(self.snd_nxt, length, t, is_retx=self.snd_nxt < self.snd_max)  # tạo gói; nếu byte này từng gửi rồi thì đánh dấu "gửi lại"
            self.snd_nxt += length                              # con trỏ "byte gửi tiếp" tiến lên một gói
            self.snd_max = max(self.snd_max, self.snd_nxt)      # ghi nhớ byte cao nhất từng gửi
            self.channel.send_to_receiver(seg)                  # đẩy gói vào kênh
            self.metrics.on_send(t, seg, self.in_flight)        # ghi số liệu
            if self._rto_timer is None:
                self._start_rto()                               # chưa có timer RTO thì bật (đếm giờ chờ ACK)

        # Bị chặn bởi cửa sổ bên nhận mà không còn gì đang bay -> cần persist timer,
        # nếu không sẽ kẹt khi ACK báo cửa sổ mới bị mất.
        blocked = self.snd_nxt < self.total_bytes and self.in_flight == 0   # còn dữ liệu nhưng không gửi được gói nào
        if blocked and self._persist_timer is None:
            self.metrics.on_event(t, "sender_blocked")                       # ghi nhận: bên gửi bị chặn
            self._persist_timer = self.sim.schedule(self._persist_interval, self._on_persist)  # hẹn: sau 1 s gọi _on_persist

    def _start_rto(self) -> None:
        # Bật timer RTO: "nếu sau self.rto giây (1 s) chưa có ACK mới thì gọi _on_rto".
        self._rto_timer = self.sim.schedule(self.rto, self._on_rto)

    # --------------------------------------------------------------------------------------
    # _on_rto – HẾT THỜI GIAN CHỜ ACK (timeout).
    # Coi như gói đã mất -> kéo snd_nxt về snd_una -> gửi lại TẤT CẢ từ đó (Go-Back-N).
    # RTO lần sau gấp đôi (1 s -> 2 s -> 4 s) để không gửi lại dồn dập.
    # --------------------------------------------------------------------------------------
    def _on_rto(self) -> None:
        self._rto_timer = None
        if self.in_flight == 0 or self.done:
            return                                   # không còn gì chờ ACK -> bỏ qua
        self.metrics.on_event(self.sim.now, "timeout")
        self.snd_nxt = self.snd_una           # Go-Back-N
        self.metrics.on_in_flight(self.sim.now, self.in_flight)   # dữ liệu đang bay coi như về 0
        if self.rto_backoff:
            self.rto = min(self.rto * 2, self.rto_max)   # nhân đôi RTO, không quá rto_max
        self._try_send()                                 # gửi lại bắt đầu từ snd_una

    # --------------------------------------------------------------------------------------
    # _on_persist – PERSIST TIMER HẾT HẠN (bên gửi đang bị chặn vì rwnd = 0).
    # Nếu cửa sổ đã mở -> gửi tiếp. Nếu vẫn đóng -> gửi PROBE (gói 1 byte cũ) để bên nhận
    # trả lời ACK kèm rwnd hiện tại, rồi hẹn lần probe sau với khoảng chờ gấp đôi.
    # Ví dụ S4: bị chặn lúc ~1,16 s -> probe lúc 2,16 s -> probe lúc 4,16 s -> …
    # --------------------------------------------------------------------------------------
    def _on_persist(self) -> None:
        self._persist_timer = None
        if self.done:
            return
        if self.in_flight > 0 or self._seg_len() <= self.window:
            self._try_send()          # cửa sổ đã mở trong lúc chờ
            return
        t = self.sim.now
        probe = Segment(max(self.snd_una - 1, 0), 1, t, is_probe=True)   # PROBE: 1 byte CŨ (đã ACK) – không chứa dữ liệu mới, chỉ để "hỏi"
        self.channel.send_to_receiver(probe)                              # gửi probe
        self.metrics.on_event(t, "probe")                                 # đếm số probe
        self._persist_interval = min(self._persist_interval * 2, self.persist_max)   # lần sau chờ gấp đôi: 1 s -> 2 s -> 4 s …
        self._persist_timer = self.sim.schedule(self._persist_interval, self._on_persist)  # hẹn lần probe tiếp theo

    def _stop_timers(self) -> None:
        # Tắt cả hai timer (gọi khi đã gửi xong).
        self.sim.cancel(self._rto_timer)
        self.sim.cancel(self._persist_timer)
        self._rto_timer = self._persist_timer = None
