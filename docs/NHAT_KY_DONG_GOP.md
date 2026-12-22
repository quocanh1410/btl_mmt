# Nhật ký đóng góp – Nhóm 09, Đề 09

## 1. Đóng góp theo thành viên

Khớp với Bảng 1.1 của báo cáo. Chi tiết từng phần xem `docs/PHAN_CONG.md`.

| Thành viên | MSSV | Đóng góp | Sản phẩm trong kho mã |
|---|---|---|---|
| Lã Quốc Anh | 20233247 | Bên gửi, tích hợp mô phỏng; demo TCP thực và bắt gói Wireshark (cùng Đức); quản lý kho mã | `src/tcpfc/sender.py`, `src/tcpfc/simulation.py`, `tests/test_sender.py`, `tests/test_end_to_end.py`, `demo/` |
| Đỗ Hoàng Minh Quân | 20233591 | Bên nhận, chỉ tiêu đo; thuyết trình | `src/tcpfc/receiver.py`, `src/tcpfc/metrics.py`, `tests/test_receiver.py`, `tests/test_metrics.py` |
| Vũ Minh Đức | 20233339 | Bộ lập lịch sự kiện; báo cáo, slide; demo TCP thực và bắt gói Wireshark (cùng Quốc Anh) | `src/tcpfc/engine.py`, `tests/test_engine.py`, `report/`, `slides/`, `demo/` |
| Lê Minh Tiến | 20233668 | Kênh truyền, script thí nghiệm và cấu hình; thuyết trình | `src/tcpfc/channel.py`, `tests/test_channel.py`, `scripts/`, `configs/` |

## 2. Mốc thực hiện

Ngày lấy theo lịch sử commit của kho mã (`git log`) và thời điểm chạy demo.

| Ngày | Công việc | Minh chứng |
|---|---|---|
| 2026-11-16 | Khởi tạo khung kho mã, quy trình Git, giao diện giữa các mô-đun, phân công | commit `chore: khởi tạo khung repo…`, `docs/GIAO_DIEN.md`, `docs/QUY_TRINH_GIT.md` |
| 2026-11-22 | Hiện thực đầy đủ mô phỏng (engine, kênh, bên gửi, bên nhận, metrics, tích hợp), 26 kiểm thử, 4 kịch bản + 5 nhóm quét (255 lần chạy), 8 biểu đồ, chương trình demo TCP thực | commit `feat: hiện thực đầy đủ mô phỏng…`, `results/`, `plots/` |
| 2026-11-25 | Thêm `scripts/trace.py` in từng bước mô phỏng bằng lời, phục vụ tìm hiểu và thuyết trình | commit `feat(scripts): trace.py…` |
| 2026-12-13 | Chú thích tiếng Việt từng dòng cho mã nguồn, kiểm thử và demo | commit `docs(code): chú thích tiếng Việt…` |
| 2026-12-15 → 12-21 | Cập nhật README, phân công, khai báo AI | các commit `Update …` |
| 12/2026 | Demo TCP thực trên một máy Windows qua loopback, bắt gói Wireshark (báo cáo mục 6.6) | `demo/pcap/demo_zero_window.pcapng`, `demo/screenshots/hinh_6_1…6_3` |
| 12/2026 | Demo TCP thực trên hai máy qua Wi-Fi, bắt gói tại máy gửi (báo cáo mục 6.7) | `demo/pcap/demo_2may.pcapng`, `demo/screenshots/hinh_6_4…6_5` |
| 12/2026 | Hoàn thiện báo cáo và slide bảo vệ | `report/`, `slides/` |
