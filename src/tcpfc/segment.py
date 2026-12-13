"""Cấu trúc dữ liệu dùng chung. Sửa file này phải qua PR và được cả nhóm approve."""
# ==========================================================================================
# FILE NÀY LÀM GÌ?
# ------------------------------------------------------------------------------------------
# Định nghĩa 2 loại "gói tin" chạy qua kênh truyền. Có thể hình dung như 2 loại phong bì:
#
#   Segment : phong bì CHỨA DỮ LIỆU, đi từ bên gửi -> bên nhận.
#             Trên phong bì ghi: "tôi chứa các byte từ số seq tới số end-1".
#
#   Ack     : phong bì XÁC NHẬN, đi ngược từ bên nhận -> bên gửi.
#             Trên phong bì ghi 2 điều:
#               ack  = "tôi đã nhận đủ mọi byte TRƯỚC số này, giờ đang chờ byte này"
#               rwnd = "bộ đệm của tôi còn trống bao nhiêu byte" -> bên gửi không được gửi quá
#
# Ví dụ với MSS = 1460:
#   Segment(seq=0,    length=1460) chứa byte 0..1459      (end = 1460)
#   Segment(seq=1460, length=1460) chứa byte 1460..2919   (end = 2920)
#   Bên nhận nhận đủ 2 gói trên -> gửi Ack(ack=2920, rwnd=...)
# ==========================================================================================

from dataclasses import dataclass  # dataclass: chỉ cần liệt kê các trường, Python tự viết hàm khởi tạo, hàm in…


# frozen=True: tạo xong thì KHÔNG sửa được nữa.
# Lý do: một gói tin đã gửi đi thì nội dung cố định; cấm sửa giúp tránh lỗi vô tình thay đổi gói đang "bay".
@dataclass(frozen=True)
class Segment:
    """Segment dữ liệu từ bên gửi sang bên nhận.

    seq     : số thứ tự byte đầu tiên trong segment
    length  : số byte dữ liệu (probe có thể là 1 byte hoặc 0 – ghi rõ giả định)
    sent_at : thời điểm gửi (s)
    """

    seq: int                 # số thứ tự của byte ĐẦU TIÊN trong gói (0, 1460, 2920, …)
    length: int              # số byte dữ liệu trong gói (thường 1460 = MSS; gói cuối cùng có thể ngắn hơn)
    sent_at: float           # thời điểm gói được gửi, tính bằng giây của đồng hồ mô phỏng
    is_probe: bool = False   # True = gói "dò hỏi" (window probe): bên gửi hỏi "còn chỗ chưa?" khi rwnd = 0
    is_retx: bool = False    # True = gói GỬI LẠI (sau khi hết thời gian chờ RTO) – dùng để đếm số byte gửi lại

    # @property cho phép viết  seg.end  (như một thuộc tính) thay vì  seg.end()
    @property
    def end(self) -> int:
        # Số thứ tự NGAY SAU byte cuối của gói. Gói chiếm khoảng [seq, end).
        # Ví dụ seq = 1460, length = 1460 -> end = 2920 (gói chứa byte 1460 … 2919).
        return self.seq + self.length


@dataclass(frozen=True)  # ACK cũng không sửa được sau khi tạo
class Ack:
    """ACK tích lũy từ bên nhận về bên gửi.

    ack  : byte tiếp theo bên nhận mong đợi (mọi byte < ack đã nhận đúng thứ tự)
    rwnd : advertised receive window (byte) tại thời điểm gửi ACK
    """

    ack: int                          # ACK TÍCH LŨY: đã nhận đủ mọi byte < ack; đang chờ byte số ack
    rwnd: int                         # cửa sổ quảng bá = chỗ trống trong bộ đệm nhận (byte). rwnd = 0 nghĩa là "dừng gửi"
    sent_at: float                    # thời điểm bên nhận gửi ACK này
    is_window_update: bool = False    # True = ACK này là WINDOW UPDATE: bên nhận chủ động báo "đã có chỗ, gửi tiếp đi"
