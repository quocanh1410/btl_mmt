# Bảng phân công – Đề 09 (Nhóm 09)

Phân công cuối cùng, khớp với Bảng 1.1 trong báo cáo (`report/BaoCao_ET4230_De09_Nhom09.docx`, mục 1.4).

| Thành viên | MSSV | Phần phụ trách |
|---|---|---|
| Lã Quốc Anh (nhóm trưởng) | 20233247 | Bên gửi (`sender.py`), tích hợp mô phỏng (`simulation.py`), demo TCP thực và Wireshark (cùng Đức) |
| Đỗ Hoàng Minh Quân | 20233591 | Bên nhận (`receiver.py`), chỉ tiêu đo (`metrics.py`), thuyết trình |
| Vũ Minh Đức | 20233339 | Báo cáo, slide, bộ lập lịch sự kiện (`engine.py`), demo TCP thực và Wireshark (cùng Quốc Anh) |
| Lê Minh Tiến | 20233668 | Kênh truyền (`channel.py`), script thí nghiệm, thuyết trình |

---

## Lã Quốc Anh – Bên gửi · Tích hợp · Demo TCP thực

- `src/tcpfc/sender.py`: cửa sổ trượt theo rwnd (`snd_una`, `snd_nxt`), xử lý ACK tích lũy,
  RTO 1 s có nhân đôi và Go-Back-N, persist timer và window probe với khoảng chờ nhân đôi.
- `src/tcpfc/simulation.py`: ghép engine, kênh, bên gửi, bên nhận, metrics; `run(config, seed)`;
  tính giới hạn lý thuyết `min(B/RTT, C·MSS/(MSS+40), R_app)`.
- Kiểm thử: `tests/test_sender.py`, `tests/test_end_to_end.py`.
- Demo TCP thực (cùng Đức): `demo/real_tcp/`, chạy một máy qua loopback (báo cáo mục 6.6) và hai máy
  qua Wi-Fi (mục 6.7), bắt gói bằng Wireshark → `demo/pcap/`, `demo/screenshots/`.
- Quản lý kho mã: review, merge, giữ CI xanh.

## Đỗ Hoàng Minh Quân – Bên nhận · Chỉ tiêu đo · Thuyết trình

- `src/tcpfc/receiver.py`: bộ đệm nhận B, `rcv_nxt`, segment sai thứ tự, rwnd có quy tắc tránh SWS,
  ứng dụng đọc định kỳ (`app_read_rate`, `app_read_interval`, tạm dừng), window update theo quy tắc
  của Linux (cửa sổ mới ≥ 2 × phần bên gửi đang biết).
- `src/tcpfc/metrics.py`: goodput, dữ liệu đang bay, mức chiếm bộ đệm, thời gian hoàn tất,
  số lần / thời gian zero window, probe, window update, timeout (trung bình theo thời gian).
- Kiểm thử: `tests/test_receiver.py`, `tests/test_metrics.py`.
- Thuyết trình phần kết quả.

## Vũ Minh Đức – Báo cáo · Slide · Engine · Demo TCP thực

- `src/tcpfc/engine.py`: bộ lập lịch sự kiện rời rạc (heap, đặt/hủy lịch, chạy theo thời gian).
- Kiểm thử: `tests/test_engine.py`.
- Báo cáo (`report/`), slide bảo vệ (`slides/`), sơ đồ và lưu đồ.
- Demo TCP thực và Wireshark (cùng Quốc Anh).

## Lê Minh Tiến – Kênh truyền · Script thí nghiệm · Thuyết trình

- `src/tcpfc/channel.py`: trễ lan truyền RTT/2, thời gian phát theo băng thông, mất gói Bernoulli có seed.
- Kiểm thử: `tests/test_channel.py`.
- Script thí nghiệm: `scripts/run_all.py`, `run_experiments.py`, `plot_results.py`, `run_once.py`,
  `trace.py`; cấu hình `configs/base.yaml`, `configs/scenarios.yaml` (4 kịch bản, 5 nhóm quét,
  51 cấu hình × 5 seed = 255 lần chạy).
- Thuyết trình phần hệ thống và thí nghiệm.

---

## Sản phẩm và nơi lưu

| Sản phẩm | Nơi lưu |
|---|---|
| Mã nguồn mô phỏng, kiểm thử | `src/tcpfc/`, `tests/` |
| Cấu hình, script, dữ liệu, biểu đồ | `configs/`, `scripts/`, `results/`, `plots/` |
| Demo TCP thực: chương trình, file bắt gói, ảnh | `demo/` |
| Báo cáo | `report/` |
| Slide bảo vệ | `slides/` |
| Nhật ký đóng góp, khai báo AI | `docs/NHAT_KY_DONG_GOP.md`, `docs/KHAI_BAO_AI.md` |
