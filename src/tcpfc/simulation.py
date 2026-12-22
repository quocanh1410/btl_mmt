"""Ghép các khối và chạy một lần mô phỏng. Phụ trách: Lã Quốc Anh."""
# ==========================================================================================
# FILE NÀY LÀM GÌ?  –  "NGƯỜI LẮP RÁP"
# ------------------------------------------------------------------------------------------
# Có 2 hàm:
#   theory_goodput(config) : tính GIỚI HẠN LÝ THUYẾT  goodput ≤ min(B/RTT, băng thông, R_app)
#                            để so sánh với kết quả mô phỏng.
#   run(config, seed)      : tạo engine, kênh, bên gửi, bên nhận, metrics -> nối lại -> chạy
#                            -> trả về từ điển kết quả (tham số + chỉ tiêu + lý thuyết).
#
# Ví dụ dùng:
#   from tcpfc.simulation import run
#   out = run(config, seed=1)
#   print(out["goodput"])        # ~99 500 byte/s với kịch bản S3
# ==========================================================================================

from __future__ import annotations

import random                      # bộ sinh số ngẫu nhiên, gieo bằng seed

from .channel import Channel
from .engine import Simulator
from .metrics import Metrics
from .receiver import Receiver
from .sender import Sender


# ------------------------------------------------------------------------------------------
# theory_goodput – GIỚI HẠN LÝ THUYẾT (khi không mất gói).
# Với cấu hình gốc:
#   giới hạn cửa sổ    = floor(65535 / 1460) × 1460 / 0,1 = 44 × 1460 / 0,1 = 642 400 B/s
#   giới hạn đường truyền = 10 Mbit/s / 8 × 1460 / 1500 ≈ 1 216 700 B/s
#   giới hạn bên nhận  = R_app (S3: 100 000 B/s)
# -> goodput lý thuyết = giới hạn nhỏ nhất; tên của nó là "nút cổ chai" (bottleneck).
# ------------------------------------------------------------------------------------------
def theory_goodput(config: dict) -> dict:
    """Giới hạn lý thuyết khi KHÔNG mất gói.

    - Giới hạn cửa sổ: mỗi RTT gửi được tối đa một cửa sổ đầy segment MSS
      -> floor(min(B, max_wnd) / MSS) · MSS / RTT
    - Giới hạn đường truyền: bandwidth · MSS / (MSS + 40)  (nếu có cấu hình băng thông)
    - Giới hạn bên nhận: tốc độ ứng dụng đọc R_app
    goodput lý thuyết = min(các giới hạn trên)
    """
    mss = int(config["mss"])                                        # 1460
    w = int(config["buffer_size"])                                  # cửa sổ lớn nhất có thể = B
    if config.get("max_wnd") is not None:
        w = min(w, int(config["max_wnd"]))                          # có giới hạn phía gửi thì lấy cái nhỏ hơn
    window_limit = (w // mss) * mss / float(config["rtt"])          # (số gói đầy vừa cửa sổ × MSS) / RTT; "//" là chia lấy phần nguyên
    app_limit = float(config["app_read_rate"])                      # giới hạn bên nhận = tốc độ ứng dụng đọc
    bw = config.get("bandwidth")
    link_limit = float(bw) / 8 * mss / (mss + 40) if bw else float("inf")   # bit/s -> byte/s, nhân tỉ lệ dữ liệu có ích (trừ 40 byte header); không cấu hình = vô hạn
    limits = {"window": window_limit, "link": link_limit, "receiver_app": app_limit}
    return {
        "theory_window_limit": window_limit,
        "theory_link_limit": link_limit,
        "theory_app_limit": app_limit,
        "theory_goodput": min(limits.values()),          # goodput lý thuyết = giới hạn NHỎ NHẤT
        "bottleneck": min(limits, key=limits.get),       # tên nút cổ chai: "window", "link" hoặc "receiver_app"
    }


# ------------------------------------------------------------------------------------------
# run – CHẠY MỘT LẦN MÔ PHỎNG.
#   config            : từ điển tham số (đọc từ configs/base.yaml + ghi đè của kịch bản)
#   seed              : số gieo cho bộ ngẫu nhiên – quyết định những gói NÀO bị mất
#   return_timeseries : True = trả kèm chuỗi thời gian (để vẽ diễn biến)
# ------------------------------------------------------------------------------------------
def run(config: dict, seed: int, return_timeseries: bool = False) -> dict:
    """Chạy 1 lần với config (dict từ YAML) và seed. Trả về chỉ tiêu + tham số + lý thuyết."""
    # Bước 1: tạo bộ ngẫu nhiên và đồng hồ
    rng = random.Random(seed)       # bộ ngẫu nhiên RIÊNG, gieo bằng seed -> cùng seed thì cùng những gói bị mất
    sim = Simulator()               # đồng hồ + sổ hẹn mới, bắt đầu từ 0

    # Bước 2: đọc tham số chính và kiểm tra hợp lệ
    total = int(config["total_bytes"])
    mss = int(config["mss"])
    buf = int(config["buffer_size"])
    if buf < mss:
        raise ValueError("buffer_size phải ≥ mss, nếu không bên gửi không bao giờ gửi được segment đầy")

    # Bước 3: tạo các khối. config.get("tên", mặc_định) = lấy tham số, không có thì dùng giá trị mặc định
    metrics = Metrics(total_bytes=total, buffer_size=buf)   # sổ ghi số liệu
    channel = Channel(                                      # kênh truyền
        sim,
        rtt=float(config["rtt"]),
        loss_rate=float(config.get("loss_rate", 0.0)),
        rng=rng,
        loss_on_ack=bool(config.get("loss_on_ack", True)),
        jitter=float(config.get("jitter", 0.0)),
        metrics=metrics,
        bandwidth=float(config["bandwidth"]) if config.get("bandwidth") else None,
    )
    sender = Sender(                                        # bên gửi
        sim, channel, metrics,
        total_bytes=total, mss=mss,
        rto=float(config["rto"]),
        init_rwnd=buf,                                      # ban đầu bên gửi tin rwnd = B (như sau bắt tay 3 bước)
        max_wnd=config.get("max_wnd"),
        persist_init=config.get("persist_init"),
        persist_max=float(config.get("persist_max", 60.0)),
        rto_backoff=bool(config.get("rto_backoff", True)),
    )
    receiver = Receiver(                                    # bên nhận
        sim, channel, metrics,
        buffer_size=buf,
        app_read_rate=float(config["app_read_rate"]),
        app_read_interval=float(config["app_read_interval"]),
        total_bytes=total, mss=mss,
        store_out_of_order=bool(config.get("store_out_of_order", True)),
        sws_avoid=bool(config.get("rx_sws_avoid", True)),
        app_pause_at=config.get("app_pause_at"),
        app_pause_duration=float(config.get("app_pause_duration") or 0.0),
    )
    channel.connect(sender, receiver)       # Bước 4: nối hai đầu kênh

    # Bước 5: khởi động và chạy
    receiver.start()                        # hẹn lần đọc đầu tiên của ứng dụng
    sender.start()                          # bên gửi gửi loạt gói đầu tiên
    sim.run(until=float(config.get("max_sim_time", 3600.0)))   # chạy tới khi sổ hẹn hết (hoặc quá 1 giờ mô phỏng – chốt an toàn)

    # Bước 6: gom kết quả
    out = {"seed": seed, **{k: v for k, v in config.items() if not isinstance(v, (dict, list))}}   # seed + toàn bộ tham số (để biết dòng kết quả ứng với cấu hình nào)
    out.update(metrics.summary())           # + các chỉ tiêu đo được (goodput, % bộ đệm, …)
    out.update(theory_goodput(config))      # + giới hạn lý thuyết để so sánh
    if return_timeseries:
        out["timeseries"] = metrics.timeseries()   # + chuỗi thời gian nếu cần vẽ diễn biến
    return out
