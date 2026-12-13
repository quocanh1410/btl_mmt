"""Bộ lập lịch sự kiện rời rạc. Chủ sở hữu: P3.

Bản khởi đầu đã chạy được để P1/P2 code song song. P3 chịu trách nhiệm kiểm thử,
mở rộng (ví dụ: log sự kiện, giới hạn số sự kiện để tránh vòng lặp vô hạn).
"""
# ==========================================================================================
# FILE NÀY LÀM GÌ?  –  "ĐỒNG HỒ + SỔ HẸN"
# ------------------------------------------------------------------------------------------
# Trong mạng thật, mọi việc xảy ra theo thời gian: gửi gói, 50 ms sau gói tới nơi, ứng dụng đọc
# mỗi 1 ms, timer RTO hết hạn sau 1 s… Engine giả lập điều đó bằng một cuốn SỔ HẸN:
#
#   1. Các khối khác ghi hẹn:      sim.schedule(0.05, receiver.on_segment, goi_tin)
#                                  nghĩa là "sau 0,05 giây nữa, hãy gọi receiver.on_segment(goi_tin)"
#   2. Engine lấy hẹn SỚM NHẤT trong sổ, NHẢY đồng hồ tới đúng giờ đó, rồi gọi hàm đã hẹn.
#   3. Hàm đó có thể ghi thêm hẹn mới (ví dụ nhận gói xong thì hẹn gửi ACK) -> lặp lại bước 2.
#   4. Sổ hết hẹn -> mô phỏng kết thúc.
#
# Ví dụ sổ hẹn chạy:
#   0,00 s  bên gửi gửi gói, ghi 2 hẹn: "0,05 s giao gói cho bên nhận" và "1,00 s hết RTO"
#   0,05 s  bên nhận nhận gói, ghi hẹn: "0,10 s giao ACK cho bên gửi"
#   0,10 s  bên gửi nhận ACK -> HỦY hẹn RTO lúc 1,00 s (vì đã có ACK)
#
# Vì đồng hồ NHẢY thẳng tới sự kiện tiếp theo (không chờ thời gian thật), mô phỏng 15 giây chỉ mất
# vài phần nghìn giây chạy máy, và cùng đầu vào thì luôn ra cùng kết quả.
# ==========================================================================================

from __future__ import annotations  # cho phép ghi chú kiểu dạng "EventHandle | None" trên các bản Python cũ

import heapq                         # heapq = hàng đợi ưu tiên (min-heap): luôn lấy ra được phần tử NHỎ NHẤT rất nhanh
import itertools                     # dùng itertools.count() để sinh dãy số 0, 1, 2, 3, …
from dataclasses import dataclass, field
from typing import Any, Callable     # chỉ dùng để ghi chú kiểu: Callable = "một hàm", Any = "kiểu gì cũng được"


# ------------------------------------------------------------------------------------------
# EventHandle = MỘT DÒNG trong sổ hẹn ("vé hẹn").
# order=True: hai vé so sánh được với nhau, so theo (time, order) -> heap biết vé nào sớm hơn.
# Các trường có compare=False không tham gia so sánh.
# ------------------------------------------------------------------------------------------
@dataclass(order=True)
class EventHandle:
    time: float                                            # giờ hẹn (giây mô phỏng, tính từ 0)
    order: int                                             # số thứ tự lúc ghi hẹn: 2 hẹn cùng giờ thì hẹn ghi TRƯỚC chạy TRƯỚC
    callback: Callable[..., Any] = field(compare=False)    # hàm sẽ được gọi khi tới giờ
    args: tuple = field(compare=False, default=())         # các tham số truyền vào hàm đó
    cancelled: bool = field(compare=False, default=False)  # True = hẹn đã bị hủy (ví dụ timer RTO được tắt vì ACK đã về)


class Simulator:
    # --------------------------------------------------------------------------------------
    # Khởi tạo: đồng hồ = 0, sổ hẹn rỗng.
    # --------------------------------------------------------------------------------------
    def __init__(self) -> None:
        self.now: float = 0.0                   # ĐỒNG HỒ mô phỏng (giây). Các khối khác đọc sim.now để biết "bây giờ là mấy giờ"
        self._queue: list[EventHandle] = []     # SỔ HẸN, lưu dạng heap: phần tử _queue[0] luôn là hẹn sớm nhất
        self._counter = itertools.count()  # phá hòa khi trùng thời điểm: FIFO

    # --------------------------------------------------------------------------------------
    # schedule – GHI MỘT HẸN MỚI
    # "Sau delay giây kể từ bây giờ, hãy gọi callback(*args)."
    # Trả về vé hẹn để sau này có thể hủy (dùng cho timer).
    # Ví dụ: bây giờ là 0,30 s; schedule(1.0, ham) -> ham sẽ chạy lúc 1,30 s.
    # --------------------------------------------------------------------------------------
    def schedule(self, delay: float, callback: Callable[..., Any], *args: Any) -> EventHandle:
        if delay < 0:
            raise ValueError("delay phải >= 0")                                 # không cho hẹn vào quá khứ
        ev = EventHandle(self.now + delay, next(self._counter), callback, args)  # giờ hẹn tuyệt đối = bây giờ + delay
        heapq.heappush(self._queue, ev)                                          # thêm vào heap (heap tự sắp xếp đúng chỗ)
        return ev                                                                # trả vé hẹn cho người gọi

    # --------------------------------------------------------------------------------------
    # cancel – HỦY MỘT HẸN (dùng để tắt timer RTO hoặc persist timer).
    # Không xóa khỏi heap (xóa giữa heap rất chậm), chỉ đánh dấu "đã hủy";
    # khi tới lượt, run() thấy dấu này sẽ bỏ qua.
    # --------------------------------------------------------------------------------------
    def cancel(self, handle: EventHandle | None) -> None:
        if handle is not None:          # cho phép gọi cancel(None) – tiện khi timer chưa từng được bật
            handle.cancelled = True     # đánh dấu hủy

    # --------------------------------------------------------------------------------------
    # run – VÒNG LẶP CHÍNH CỦA MÔ PHỎNG
    # Lặp: lấy hẹn sớm nhất -> nhảy đồng hồ tới giờ đó -> gọi hàm.
    #   until      : dừng khi hẹn tiếp theo muộn hơn mốc này (None = chạy tới khi sổ hết hẹn)
    #   max_events : chốt an toàn, phòng code lỗi tạo hẹn vô tận
    # --------------------------------------------------------------------------------------
    def run(self, until: float | None = None, max_events: int = 10_000_000) -> None:
        n = 0                                       # đếm số sự kiện đã xử lý
        while self._queue:                          # còn hẹn trong sổ thì còn chạy
            ev = self._queue[0]                     # NHÌN (chưa lấy ra) hẹn sớm nhất
            if until is not None and ev.time > until:
                self.now = until                    # hẹn sớm nhất đã vượt mốc 'until' -> đặt đồng hồ = until rồi dừng
                return
            heapq.heappop(self._queue)              # LẤY hẹn sớm nhất ra khỏi sổ
            if ev.cancelled:
                continue                            # hẹn đã bị hủy -> bỏ qua, xét hẹn kế tiếp
            self.now = ev.time                      # NHẢY đồng hồ tới đúng giờ hẹn
            ev.callback(*ev.args)                   # GỌI hàm đã hẹn (hàm này có thể ghi thêm hẹn mới vào sổ)
            n += 1
            if n >= max_events:                     # quá nhiều sự kiện -> nhiều khả năng code bị lặp vô hạn
                raise RuntimeError("Vượt quá max_events – nghi vòng lặp vô hạn")

    # --------------------------------------------------------------------------------------
    # stop – xóa sạch sổ hẹn, run() sẽ kết thúc ngay ở vòng lặp tiếp theo.
    # --------------------------------------------------------------------------------------
    def stop(self) -> None:
        self._queue.clear()
