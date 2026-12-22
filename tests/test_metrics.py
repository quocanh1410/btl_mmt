"""Kiểm thử chỉ tiêu đo. Phụ trách: Đỗ Hoàng Minh Quân."""
# ==========================================================================================
# KIỂM THỬ METRICS (metrics.py) – 2 test
#   1. Trung bình theo thời gian tính đúng.
#   2. Thời gian hoàn tất và goodput tính đúng.
# ==========================================================================================
import pytest

from tcpfc.metrics import Metrics


def test_time_weighted_mean_step_function():
    # giá trị 0 trong [0,1), 10 trong [1,3) -> trung bình trên [0,3] = 20/3
    s = [(0.0, 0), (1.0, 10)]                                       # chuỗi thời gian: 0 từ 0 s, đổi thành 10 từ 1 s
    assert Metrics.time_weighted_mean(s, 3.0) == pytest.approx(20 / 3)   # (0×1 + 10×2) / 3 = 6,67


def test_completion_time_and_goodput():
    # Ứng dụng đọc 500 byte lúc 1 s và 500 byte lúc 2 s -> đủ 1000 byte lúc 2 s
    m = Metrics(total_bytes=1000, buffer_size=4000)
    m.on_app_read(1.0, 500)
    m.on_app_read(2.0, 500)
    out = m.summary()
    assert out["completion_time"] == pytest.approx(2.0)     # hoàn tất lúc 2 s
    assert out["goodput"] == pytest.approx(500.0)           # goodput = 1000 byte / 2 s = 500 byte/s
