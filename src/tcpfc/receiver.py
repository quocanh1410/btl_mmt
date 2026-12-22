"""Bên nhận TCP: bộ đệm, rwnd, ứng dụng đọc. Phụ trách: Đỗ Hoàng Minh Quân.

Giả định (ghi vào báo cáo):
- Bộ đệm nhận cố định buffer_size = B byte, chứa cả dữ liệu đúng thứ tự chưa được ứng dụng
  đọc lẫn segment đến sai thứ tự (nếu store_out_of_order = True).
- Chỗ trống = B − (byte đang nằm trong bộ đệm). Segment chỉ được nhận nếu nằm trọn trong
  [rcv_nxt, rcv_nxt + chỗ trống); nếu không thì bị bỏ (bên gửi sẽ gửi lại).
- rwnd quảng bá = chỗ trống, NHƯNG nếu chỗ trống < min(MSS, B/2) thì báo rwnd = 0
  (tránh Silly Window Syndrome phía nhận – RFC 1122 §4.2.3.3, Linux làm tương tự).
  Tắt bằng rx_sws_avoid = False để rwnd = chỗ trống đúng nghĩa đen.
- ACK ngay cho mỗi segment đến (không delayed ACK), ACK tích lũy = rcv_nxt.
- Window probe không mang dữ liệu mới: chỉ được trả lời bằng ACK kèm rwnd hiện tại.
- Ứng dụng đọc định kỳ mỗi app_read_interval giây, mỗi lần tối đa app_read_rate·interval byte
  (phần lẻ byte được cộng dồn sang lần sau). Tùy chọn: ứng dụng ngừng đọc trong khoảng
  [app_pause_at, app_pause_at + app_pause_duration) – mô phỏng ứng dụng bận/treo.
- Window update (như Linux tcp_cleanup_rbuf): sau khi ứng dụng đọc, nếu cửa sổ mới
  ≥ 2 × phần cửa sổ còn lại đã báo cho bên gửi (và > 0) thì chủ động gửi ACK báo cửa sổ mới.
  Trường hợp quan trọng nhất: đã báo rwnd = 0, nay có ≥ 1 MSS chỗ trống -> gửi ngay.
"""
# ==========================================================================================
# FILE NÀY LÀM GÌ?  –  BÊN NHẬN
# ------------------------------------------------------------------------------------------
# Hình dung bộ đệm nhận là một cái CỐC dung tích B = 65535 byte:
#
#   [ dữ liệu đã đến, ứng dụng CHƯA đọc | chỗ trống = rwnd ]
#     <---------------- B ---------------->
#
#   - Gói dữ liệu tới -> đổ vào cốc (đầy thêm).
#   - Ứng dụng đọc     -> rót ra khỏi cốc (vơi đi, có thêm chỗ trống).
#   - Mỗi ACK gửi về bên gửi kèm rwnd = chỗ trống, để bên gửi không đổ tràn cốc.
#
# Bên nhận có 3 việc:
#   1. on_segment : nhận gói -> cất vào bộ đệm -> trả ACK (ack = rcv_nxt, kèm rwnd).
#   2. rwnd       : tính chỗ trống để báo; có LUẬT CHỐNG SWS (chỗ trống < 1 gói thì báo 0).
#   3. _app_read  : ứng dụng đọc định kỳ (mỗi 1 ms) -> giải phóng chỗ -> nếu cửa sổ mở rộng đáng kể
#                   thì chủ động gửi WINDOW UPDATE để bên gửi gửi tiếp ngay.
# ==========================================================================================

from __future__ import annotations

import math                           # math.floor: làm tròn xuống (số byte phải là số nguyên)

from .engine import Simulator
from .segment import Ack, Segment


class Receiver:
    # --------------------------------------------------------------------------------------
    # Khởi tạo bên nhận.
    # --------------------------------------------------------------------------------------
    def __init__(
        self,
        sim: Simulator,                     # engine dùng chung
        channel,                            # kênh để gửi ACK về: channel.send_to_sender(...)
        metrics,                            # nơi ghi số liệu
        buffer_size: int,                   # B – dung lượng bộ đệm nhận (65535 byte)
        app_read_rate: float,               # R_app – tốc độ ứng dụng đọc (byte/s), ví dụ 1e5 = 100 kB/s
        app_read_interval: float,           # chu kỳ ứng dụng đọc (giây), mặc định 0.001 = 1 ms
        total_bytes: int,                   # tổng số byte sẽ nhận (để biết khi nào xong)
        mss: int,                           # 1460 – dùng cho luật chống SWS
        store_out_of_order: bool = True,    # True = giữ lại gói đến sai thứ tự chờ phần còn thiếu
        sws_avoid: bool = True,             # True = bật luật chống Silly Window Syndrome
        app_pause_at: float | None = None,  # thời điểm ứng dụng ngừng đọc (S4: 1.0 s); None = không bao giờ ngừng
        app_pause_duration: float = 0.0,    # ngừng đọc trong bao lâu (S4: 5.0 s)
    ) -> None:
        # Lưu các tham số
        self.sim = sim
        self.channel = channel
        self.metrics = metrics
        self.buffer_size = buffer_size
        self.app_read_rate = app_read_rate
        self.app_read_interval = app_read_interval
        self.total_bytes = total_bytes
        self.mss = mss
        self.store_out_of_order = store_out_of_order
        self.sws_avoid = sws_avoid
        self.app_pause_at = app_pause_at
        self.app_pause_duration = app_pause_duration

        # Trạng thái bên nhận
        self.rcv_nxt = 0               # byte tiếp theo mong đợi
        self.in_order_bytes = 0        # byte đúng thứ tự đang nằm trong buffer chờ ứng dụng đọc
        self.ooo: dict[int, int] = {}  # seq -> length, segment ngoài thứ tự
        self.delivered_bytes = 0       # byte ứng dụng đã đọc
        self._read_credit = 0.0        # phần lẻ byte được phép đọc cộng dồn
        self._was_zero = False         # lần cập nhật trước rwnd có bằng 0 không (để đếm số LẦN rwnd rơi về 0)
        self._adv_right_edge = buffer_size   # mép phải cửa sổ đã báo gần nhất (rcv_nxt + rwnd)

    # ======================================================================================
    # CÁC THUỘC TÍNH TÍNH SẴN
    # ======================================================================================
    # ------------------------------------------------------------------ API
    @property
    def buffered_bytes(self) -> int:
        # Tổng số byte đang chiếm bộ đệm = phần đúng thứ tự chưa đọc + các gói sai thứ tự đang giữ.
        return self.in_order_bytes + sum(self.ooo.values())

    @property
    def free_space(self) -> int:
        # Chỗ trống thật = B − dữ liệu đang nằm trong bộ đệm. Ví dụ 65535 − 50000 = 15535.
        return max(0, self.buffer_size - self.buffered_bytes)

    @property
    def rwnd(self) -> int:
        """Cửa sổ quảng bá trong ACK."""
        # rwnd = con số ghi vào ACK để báo bên gửi.
        # LUẬT CHỐNG SWS: nếu chỗ trống nhỏ hơn 1 gói (1460 byte) thì báo luôn 0,
        # để bên gửi không phải gửi những gói tí hon (ví dụ 200 byte) rất lãng phí.
        free = self.free_space
        if self.sws_avoid and free < min(self.mss, self.buffer_size // 2):
            return 0        # chỗ trống quá nhỏ -> báo 0
        return free         # bình thường: rwnd = chỗ trống

    # ======================================================================================
    # CÁC HÀM BÊN NGOÀI GỌI
    # ======================================================================================
    def start(self) -> None:
        # simulation.py gọi lúc t = 0: hẹn lần đọc đầu tiên của ứng dụng (sau 1 chu kỳ đọc).
        self.sim.schedule(self.app_read_interval, self._app_read)

    # --------------------------------------------------------------------------------------
    # on_segment – KÊNH GỌI HÀM NÀY KHI MỘT GÓI TỚI BÊN NHẬN.
    # Gói có dữ liệu mới thì cất vào bộ đệm; dù thế nào cũng trả một ACK kèm rwnd hiện tại
    # (kể cả với probe – đó chính là "câu trả lời" cho câu hỏi "còn chỗ chưa?").
    # --------------------------------------------------------------------------------------
    def on_segment(self, seg: Segment) -> None:
        if not seg.is_probe and seg.end > self.rcv_nxt:
            self._accept(seg)            # gói có dữ liệu mới (không phải probe, không trùng hoàn toàn) -> thử cất vào bộ đệm
        # trùng lặp, probe hoặc bị bỏ: vẫn trả ACK với trạng thái hiện tại
        self._after_buffer_change()      # ghi mức bộ đệm, rwnd; phát hiện zero window
        self._send_ack()                 # gửi ACK: ack = rcv_nxt, kèm rwnd

    # ======================================================================================
    # CÁC HÀM NỘI BỘ
    # ======================================================================================
    # --------------------------------------------------------------------------------------
    # _accept – CẤT GÓI VÀO BỘ ĐỆM.
    #   - Gói vượt chỗ trống -> BỎ (đây là lý do bộ đệm không bao giờ tràn).
    #   - Gói đúng thứ tự (bắt đầu đúng ở rcv_nxt) -> cất vào, rcv_nxt tiến lên.
    #   - Gói đến sớm (có lỗ phía trước, do gói trước bị mất) -> giữ riêng trong self.ooo.
    # Ví dụ: đang chờ byte 0, gói [1460, 2920) tới trước -> giữ trong ooo, ACK vẫn = 0.
    #        Sau đó gói [0, 1460) tới -> cất vào, rồi ghép luôn gói đang giữ -> rcv_nxt = 2920.
    # --------------------------------------------------------------------------------------
    def _accept(self, seg: Segment) -> None:
        start = max(seg.seq, self.rcv_nxt)          # cắt phần đã nhận (nếu chồng lấn)
        new_len = seg.end - start                    # số byte thật sự mới trong gói
        right_edge = self.rcv_nxt + self.free_space  # chỗ thực sự còn trống
        if seg.end > right_edge:
            self.metrics.on_event(self.sim.now, "rx_drop_full")   # gói vượt chỗ trống -> bỏ, không cho tràn bộ đệm
            return
        if start == self.rcv_nxt:
            self.in_order_bytes += new_len           # gói đúng thứ tự: cất vào phần "chờ ứng dụng đọc"
            self.rcv_nxt += new_len                  # byte mong đợi tiếp theo tiến lên
            # ghép các segment ngoài thứ tự đã liền mạch
            while self.rcv_nxt in self.ooo:
                ln = self.ooo.pop(self.rcv_nxt)      # gói đang giữ giờ đã nối liền -> chuyển sang phần đúng thứ tự
                self.in_order_bytes += ln
                self.rcv_nxt += ln
        elif self.store_out_of_order:
            if start not in self.ooo:
                self.ooo[start] = new_len            # gói đến sớm: giữ lại, chờ gói còn thiếu phía trước
                self.metrics.on_event(self.sim.now, "rx_out_of_order")
        else:
            self.metrics.on_event(self.sim.now, "rx_drop_out_of_order")   # cấu hình không giữ gói sai thứ tự -> bỏ

    # --------------------------------------------------------------------------------------
    # _after_buffer_change – gọi MỖI KHI bộ đệm thay đổi (nhận gói hoặc ứng dụng đọc).
    # Ghi lại mức bộ đệm và rwnd; nếu rwnd vừa rơi từ > 0 xuống 0 thì đếm 1 lần zero window.
    # --------------------------------------------------------------------------------------
    def _after_buffer_change(self) -> None:
        t = self.sim.now
        rw = self.rwnd
        self.metrics.on_buffer_change(t, self.buffered_bytes, rw)   # ghi chuỗi thời gian bộ đệm và rwnd (vẽ hình 12, 13)
        if rw == 0 and not self._was_zero:
            self.metrics.on_event(t, "zero_window")                  # rwnd vừa chuyển về 0 -> đếm 1 lần
        self._was_zero = rw == 0                                     # nhớ trạng thái cho lần sau

    # --------------------------------------------------------------------------------------
    # _send_ack – GỬI ACK về bên gửi: ack = rcv_nxt (byte đang chờ), kèm rwnd hiện tại.
    # Đồng thời nhớ "mép phải" cửa sổ vừa báo (rcv_nxt + rwnd) để sau này quyết định
    # có cần gửi window update hay không.
    # --------------------------------------------------------------------------------------
    def _send_ack(self, is_window_update: bool = False) -> None:
        rw = self.rwnd
        self._adv_right_edge = self.rcv_nxt + rw    # bên gửi giờ tin rằng được gửi tới byte này
        self.channel.send_to_sender(Ack(self.rcv_nxt, rw, self.sim.now, is_window_update))

    def _advertised_remaining(self) -> int:
        """Phần cửa sổ bên gửi đang tin là còn dùng được (theo lần báo gần nhất)."""
        # Ví dụ lần trước báo mép phải = 60000, nay rcv_nxt = 60000 -> còn 0 (bên gửi đang bị chặn).
        return max(0, self._adv_right_edge - self.rcv_nxt)

    def _app_paused(self, t: float) -> bool:
        # True nếu thời điểm t nằm trong khoảng ứng dụng ngừng đọc (chỉ có ở kịch bản S4: từ 1 s tới 6 s).
        return (self.app_pause_at is not None
                and self.app_pause_at <= t < self.app_pause_at + self.app_pause_duration)

    # --------------------------------------------------------------------------------------
    # _app_read – ỨNG DỤNG ĐỌC DỮ LIỆU RA KHỎI BỘ ĐỆM (chạy lặp lại mỗi app_read_interval).
    # Mỗi lần được đọc R_app × chu kỳ byte. Ví dụ S3: 100 000 B/s × 0,001 s = 100 byte mỗi 1 ms.
    # Đọc xong, nếu cửa sổ mở rộng đáng kể (≥ 2 lần phần bên gửi còn dùng được) thì gửi WINDOW UPDATE.
    # Trường hợp quan trọng nhất: trước đó đã báo rwnd = 0 (bên gửi đang bị chặn), nay có chỗ
    # -> báo ngay, bên gửi không phải chờ tới lần probe tiếp theo.
    # --------------------------------------------------------------------------------------
    def _app_read(self) -> None:
        t = self.sim.now
        if self._app_paused(t):
            self.sim.schedule(self.app_read_interval, self._app_read)   # đang ngừng đọc: không đọc gì, chỉ hẹn lần sau
            return
        self._read_credit += self.app_read_rate * self.app_read_interval   # cộng "quyền đọc" của chu kỳ này (có thể lẻ, ví dụ 100,5 byte)
        n = min(self.in_order_bytes, math.floor(self._read_credit))       # số byte thực đọc: không quá quyền đọc, không quá dữ liệu đang có
        if n > 0:
            self.in_order_bytes -= n          # lấy n byte ra khỏi bộ đệm -> có thêm n byte chỗ trống
            self.delivered_bytes += n         # cộng vào tổng đã giao cho ứng dụng
            self._read_credit -= n            # trừ quyền đọc đã dùng (phần lẻ giữ lại cho lần sau)
            self.metrics.on_app_read(t, n)    # ghi số liệu (để tính goodput và thời gian hoàn tất)
            self._after_buffer_change()       # bộ đệm thay đổi -> cập nhật rwnd
        # Khi đệm rỗng, ứng dụng chờ dữ liệu: không tích lũy quyền đọc quá 1 chu kỳ
        self._read_credit = min(self._read_credit, self.app_read_rate * self.app_read_interval)

        if n > 0:
            new, cur = self.rwnd, self._advertised_remaining()   # new = cửa sổ có thể báo bây giờ; cur = phần bên gửi đang tin là còn
            if new > 0 and new >= 2 * cur:
                self.metrics.on_event(t, "window_update")        # đếm số window update
                self._send_ack(is_window_update=True)            # chủ động báo bên gửi: "đã có chỗ, gửi tiếp đi"

        if self.delivered_bytes < self.total_bytes:
            self.sim.schedule(self.app_read_interval, self._app_read)   # chưa đọc đủ -> hẹn lần đọc tiếp theo
