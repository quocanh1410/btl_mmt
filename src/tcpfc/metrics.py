"""Ghi log và tính chỉ tiêu. Phụ trách: Đỗ Hoàng Minh Quân.

Định nghĩa chỉ tiêu (đưa vào báo cáo, mục Thiết kế thí nghiệm):
- completion_time (s)        = thời điểm ứng dụng nhận đọc xong byte cuối cùng
- goodput (byte/s)           = total_bytes / completion_time   (goodput_mbps = goodput·8/10^6)
- avg_in_flight (byte)       = trung bình THEO THỜI GIAN của snd_nxt − snd_una
- avg_buffer, max_buffer     = trung bình theo thời gian / cực đại của byte trong bộ đệm nhận
- avg_buffer_pct             = avg_buffer / B · 100 (%)
- zero_window_count          = số lần rwnd chuyển về 0;  zero_window_time (s) = tổng thời gian rwnd = 0
- timeout_count, probe_count, window_update_count, retx_bytes, data_lost, ack_lost
Trung bình theo thời gian của hàm bậc thang: sum(v_i · (t_{i+1} − t_i)) / T.
"""
# ==========================================================================================
# FILE NÀY LÀM GÌ?  –  "CUỐN SỔ GHI CHÉP"
# ------------------------------------------------------------------------------------------
# Trong lúc chạy: các khối khác gọi các hàm on_… để báo "vừa xảy ra chuyện gì":
#     on_send (gửi gói), on_ack_received (nhận ACK), on_buffer_change (bộ đệm đổi),
#     on_app_read (ứng dụng đọc), on_event (probe, timeout, zero_window, …)
# Cuối lần chạy: summary() tính ra 4 chỉ tiêu đề yêu cầu và các bộ đếm:
#     goodput, dữ liệu đang bay trung bình, % bộ đệm bị chiếm, thời gian hoàn tất, …
#
# Mỗi đại lượng thay đổi theo thời gian được lưu là "chuỗi thời gian":
#     danh sách các cặp (thời điểm, giá trị), CHỈ thêm điểm khi giá trị thay đổi.
#     Ví dụ ts_buffer = [(0.0, 0), (0.05, 1460), (0.051, 2920), …]
# ==========================================================================================

from __future__ import annotations

import math                         # math.nan = "không phải số", dùng khi lần chạy không hoàn tất
from collections import Counter     # Counter: từ điển dùng để đếm, ví dụ events["probe"] += 1

from .segment import Ack, Segment


class Metrics:
    # --------------------------------------------------------------------------------------
    # Khởi tạo sổ ghi: tất cả chuỗi thời gian bắt đầu tại t = 0.
    # --------------------------------------------------------------------------------------
    def __init__(self, total_bytes: int, buffer_size: int) -> None:
        self.total_bytes = total_bytes                                    # tổng byte cần chuyển (để tính goodput)
        self.buffer_size = buffer_size                                    # B (để tính % bộ đệm)
        self.events: Counter[str] = Counter()                             # bộ đếm sự kiện: probe, timeout, zero_window, …
        self.ts_in_flight: list[tuple[float, int]] = [(0.0, 0)]           # chuỗi thời gian: dữ liệu đang bay (bắt đầu = 0)
        self.ts_buffer: list[tuple[float, int]] = [(0.0, 0)]              # chuỗi thời gian: byte trong bộ đệm nhận (bắt đầu = 0)
        self.ts_rwnd: list[tuple[float, int]] = [(0.0, buffer_size)]      # chuỗi thời gian: rwnd (bắt đầu = B, bộ đệm rỗng)
        self.ts_delivered: list[tuple[float, int]] = [(0.0, 0)]           # chuỗi thời gian: tổng byte ứng dụng đã đọc
        self.bytes_sent = 0                                               # tổng byte bên gửi đã gửi (tính cả gửi lại)
        self.retx_bytes = 0                                               # trong đó bao nhiêu byte là gửi lại
        self.delivered = 0                                                # tổng byte ứng dụng đã đọc
        self.completion_time: float | None = None                         # lúc đọc xong byte cuối (None = chưa xong)
        self.last_time = 0.0                                              # thời điểm muộn nhất từng được ghi
        self.event_log: list[tuple[float, str]] = []   # (thời điểm, tên sự kiện)

    # ======================================================================================
    # CÁC HÀM GHI (module khác gọi trong lúc mô phỏng chạy)
    # ======================================================================================
    # ----------------------------------------------------- hàm ghi (module khác gọi)
    @staticmethod
    def _push(series: list[tuple[float, int]], t: float, v: int) -> None:
        # Thêm điểm (t, v) vào một chuỗi thời gian, nhưng tiết kiệm:
        if series and series[-1][0] == t:
            series[-1] = (t, v)          # cùng thời điểm: giữ giá trị cuối
        elif not series or series[-1][1] != v:
            series.append((t, v))        # giá trị đổi -> thêm điểm mới; giá trị không đổi -> không thêm

    def _tick(self, t: float) -> None:
        self.last_time = max(self.last_time, t)   # cập nhật thời điểm muộn nhất

    def on_send(self, t: float, seg: Segment, in_flight: int | None = None) -> None:
        # Bên gửi vừa gửi một gói
        self._tick(t)
        self.bytes_sent += seg.length                 # cộng số byte đã gửi
        if seg.is_retx:
            self.retx_bytes += seg.length             # là gói gửi lại -> cộng vào retx_bytes
        if in_flight is not None:
            self._push(self.ts_in_flight, t, in_flight)   # ghi dữ liệu đang bay (vừa tăng)

    def on_ack_received(self, t: float, ack: Ack, in_flight: int) -> None:
        # Bên gửi vừa nhận ACK -> dữ liệu đang bay giảm
        self._tick(t)
        self._push(self.ts_in_flight, t, in_flight)

    def on_in_flight(self, t: float, in_flight: int) -> None:
        # Ghi trực tiếp dữ liệu đang bay (dùng khi timeout kéo nó về 0)
        self._tick(t)
        self._push(self.ts_in_flight, t, in_flight)

    def on_buffer_change(self, t: float, buffered_bytes: int, rwnd: int) -> None:
        # Bộ đệm nhận vừa thay đổi -> ghi mức bộ đệm và rwnd
        self._tick(t)
        self._push(self.ts_buffer, t, buffered_bytes)
        self._push(self.ts_rwnd, t, rwnd)

    def on_app_read(self, t: float, nbytes: int) -> None:
        # Ứng dụng vừa đọc nbytes byte
        self._tick(t)
        self.delivered += nbytes                                   # cộng dồn tổng đã đọc
        self._push(self.ts_delivered, t, self.delivered)
        if self.completion_time is None and self.delivered >= self.total_bytes:
            self.completion_time = t                               # đọc đủ 1 MB -> đây là THỜI GIAN HOÀN TẤT

    def on_event(self, t: float, name: str) -> None:
        # Ghi một sự kiện có tên: "probe", "timeout", "zero_window", "window_update", "data_lost", …
        self._tick(t)
        self.events[name] += 1                  # tăng bộ đếm của sự kiện đó
        self.event_log.append((t, name))        # lưu cả thời điểm (để vẽ tam giác probe / window update trên hình 13)

    # ======================================================================================
    # CÁC HÀM TÍNH CHỈ TIÊU (gọi sau khi mô phỏng chạy xong)
    # ======================================================================================
    # --------------------------------------------------------------------------------------
    # time_weighted_mean – TRUNG BÌNH THEO THỜI GIAN.
    # Giá trị giữ càng lâu thì đóng góp càng nhiều (không phải cộng các điểm rồi chia).
    # Ví dụ: 0 trong 1 giây, rồi 10 trong 2 giây -> (0×1 + 10×2) / 3 = 6,67.
    # --------------------------------------------------------------------------------------
    @staticmethod
    def time_weighted_mean(series: list[tuple[float, int]], t_end: float) -> float:
        if t_end <= 0 or not series:
            return 0.0
        total = 0.0
        for i, (t, v) in enumerate(series):
            if t >= t_end:
                break                                                       # bỏ phần sau thời điểm kết thúc
            t_next = series[i + 1][0] if i + 1 < len(series) else t_end     # giá trị v giữ nguyên tới điểm kế tiếp
            total += v * (min(t_next, t_end) - t)                           # cộng: giá trị × thời gian giữ giá trị đó
        return total / t_end                                                # chia tổng thời gian

    # --------------------------------------------------------------------------------------
    # time_at_value – TỔNG THỜI GIAN một chuỗi bằng đúng 'value'.
    # Dùng để tính "tổng thời gian rwnd = 0" (zero_window_time). Ví dụ S4: 4,9 giây.
    # --------------------------------------------------------------------------------------
    @staticmethod
    def time_at_value(series: list[tuple[float, int]], value: int, t_end: float) -> float:
        tot = 0.0
        for i, (t, v) in enumerate(series):
            if t >= t_end:
                break
            t_next = series[i + 1][0] if i + 1 < len(series) else t_end
            if v == value:
                tot += min(t_next, t_end) - t     # đoạn này có giá trị bằng 'value' -> cộng độ dài đoạn
        return tot

    # --------------------------------------------------------------------------------------
    # summary – TÍNH TOÀN BỘ CHỈ TIÊU của một lần chạy, trả về một từ điển.
    # Mỗi từ điển này sau đó thành MỘT DÒNG trong file CSV kết quả.
    # --------------------------------------------------------------------------------------
    def summary(self) -> dict:
        done = self.completion_time is not None                    # lần chạy có hoàn tất không
        t_end = self.completion_time if done else self.last_time   # mốc thời gian để tính trung bình
        goodput = self.total_bytes / self.completion_time if done and self.completion_time > 0 else math.nan  # GOODPUT = dữ liệu có ích / thời gian hoàn tất
        avg_buf = self.time_weighted_mean(self.ts_buffer, t_end)   # mức bộ đệm trung bình (byte)
        return {
            "completed": done,                                                # đã chuyển xong toàn bộ chưa
            "completion_time": self.completion_time if done else math.nan,   # thời gian hoàn tất (s)
            "goodput": goodput,                                               # byte/s
            "goodput_mbps": goodput * 8 / 1e6,                                # đổi sang Mbit/s
            "avg_in_flight": self.time_weighted_mean(self.ts_in_flight, t_end),  # dữ liệu đang bay trung bình (byte)
            "max_in_flight": max(v for _, v in self.ts_in_flight),           # dữ liệu đang bay lớn nhất
            "avg_buffer": avg_buf,                                            # mức bộ đệm trung bình (byte)
            "avg_buffer_pct": 100.0 * avg_buf / self.buffer_size,            # % bộ đệm bị chiếm (S3: 77 %)
            "max_buffer": max(v for _, v in self.ts_buffer),                 # mức bộ đệm cao nhất – luôn ≤ B (không tràn)
            "zero_window_count": self.events["zero_window"],                 # số lần rwnd rơi về 0
            "zero_window_time": self.time_at_value(self.ts_rwnd, 0, t_end),  # tổng thời gian rwnd = 0 (s)
            "timeout_count": self.events["timeout"],                         # số lần hết RTO
            "probe_count": self.events["probe"],                             # số probe đã gửi
            "window_update_count": self.events["window_update"],             # số window update
            "sender_blocked_count": self.events["sender_blocked"],           # số lần bên gửi bị chặn
            "data_lost": self.events["data_lost"],                           # số gói dữ liệu bị mất
            "ack_lost": self.events["ack_lost"],                             # số ACK bị mất
            "bytes_sent": self.bytes_sent,                                   # tổng byte đã gửi (cả gửi lại)
            "retx_bytes": self.retx_bytes,                                   # số byte gửi lại
        }

    def timeseries(self) -> dict[str, list[tuple[float, int]]]:
        # Trả về các chuỗi thời gian thô – dùng để vẽ diễn biến theo thời gian (hình 12, 13).
        return {
            "in_flight": self.ts_in_flight,
            "buffer": self.ts_buffer,
            "rwnd": self.ts_rwnd,
            "delivered": self.ts_delivered,
            "events": self.event_log,
        }
