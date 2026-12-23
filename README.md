# ET4230 – Đề 09: TCP Flow Control (Sliding Window & Receiver Window)

Mô phỏng sự kiện rời rạc (discrete-event) bên gửi / bên nhận TCP ở mức trừu tượng:
sequence/ACK tích lũy, bộ đệm nhận, **advertised window (rwnd)**, hành vi khi bộ đệm đầy
(zero window + persist/probe). Mục tiêu chính: minh họa và đo **phía nhận trở thành nút cổ chai**.



## Thành viên & phân công (chi tiết ở [docs/PHAN_CONG.md](docs/PHAN_CONG.md))

Nhóm 09 – Giảng viên hướng dẫn: PGS.TS. Trần Quang Vinh

| Thành viên | MSSV | Phần phụ trách |
|---|---|---|
| Lã Quốc Anh | 20233247 | Bên gửi (`sender.py`), tích hợp mô phỏng (`simulation.py`), demo TCP thực và Wireshark (cùng Đức) |
| Đỗ Hoàng Minh Quân | 20233591 | Bên nhận (`receiver.py`), chỉ tiêu đo (`metrics.py`), thuyết trình |
| Vũ Minh Đức | 20233339 | Báo cáo, slide, bộ lập lịch sự kiện (`engine.py`), demo TCP thực và Wireshark (cùng Quốc Anh) |
| Lê Minh Tiến | 20233668 | Kênh truyền (`channel.py`), script thí nghiệm, thuyết trình |

## Cấu trúc thư mục

```
.
├── src/tcpfc/          # mã nguồn mô phỏng (package Python)
│   ├── engine.py       # bộ lập lịch sự kiện (Đức)
│   ├── channel.py      # kênh: trễ RTT/2, băng thông, mất gói (Tiến)
│   ├── segment.py      # cấu trúc Segment / Ack dùng chung
│   ├── sender.py       # bên gửi: sliding window, RTO, persist timer (Quốc Anh)
│   ├── receiver.py     # bên nhận: buffer, rwnd, app read, window update (Quân)
│   ├── metrics.py      # ghi log & tính chỉ tiêu (Quân)
│   └── simulation.py   # ghép các khối, chạy 1 lần mô phỏng (Quốc Anh)
├── configs/            # tham số gốc và kịch bản YAML (Tiến)
├── scripts/            # run_all.py, run_once.py, run_experiments.py, plot_results.py, trace.py (Tiến)
├── tests/              # 26 kiểm thử pytest
├── results/            # summary.csv (mean/std), raw/*.csv mỗi lần chạy, chuỗi thời gian
├── plots/              # 8 biểu đồ PNG
├── demo/               # demo TCP thực (1 máy và 2 máy) + Wireshark: chương trình, pcap, ảnh chụp
├── report/             # báo cáo
├── slides/             # slide bảo vệ
└── docs/               # mô tả kỹ thuật, phân công, giao diện module, quy trình git, nhật ký, khai báo AI
```

## Chạy nhanh (3 lệnh)

Yêu cầu: **Python ≥ 3.10** (Windows / macOS / Linux).

```bash
git clone https://github.com/quocanh1410/btl_mmt.git && cd btl_mmt
pip install -r requirements.txt
python scripts/run_all.py
```

`run_all.py` lần lượt: chạy 26 kiểm thử → chạy toàn bộ thí nghiệm (51 cấu hình × 5 seed, khoảng 10 giây)
→ vẽ 8 biểu đồ vào `plots/` → ghi `results/ENVIRONMENT.md`. Kết quả tổng hợp: `results/summary.csv`.

> Nếu máy có nhiều bản Python, dùng `python3` thay cho `python`. Muốn môi trường riêng:
> `python -m venv .venv` rồi `source .venv/bin/activate` (Windows: `.venv\Scripts\activate`) trước khi `pip install`.

### Chạy 1 lần, thử tham số tùy ý

```bash
python scripts/run_once.py                                    # cấu hình mặc định configs/base.yaml
python scripts/run_once.py --scenario S4_tam_dung --plot      # kịch bản S4, vẽ plots/run_once.png
python scripts/run_once.py --set app_read_rate=2e5 rtt=0.05 loss_rate=0.01 --seed 3
python scripts/trace.py --pause                               # in từng bước bằng lời (để hiểu code chạy thế nào)
```

Các tham số (byte, giây, byte/giây) nằm trong `configs/base.yaml`; kịch bản và tham số quét trong
`configs/scenarios.yaml`.

### Từng bước riêng lẻ

```bash
python -m pytest -q                      # kiểm thử
python scripts/run_experiments.py        # thí nghiệm -> results/summary.csv, results/raw/*.csv
python scripts/plot_results.py           # biểu đồ -> plots/
```

### Demo TCP thực + Wireshark (1 máy qua loopback hoặc 2 máy qua Wi-Fi)

Xem [demo/README.md](demo/README.md). Kết quả: zero window, probe với khoảng chờ nhân đôi
(0,31 → 0,61 → 1,22 → 2,41 → 4,81 s) và window update; khi ứng dụng đọc chậm, tốc độ truyền bằng tốc độ đọc
(báo cáo mục 6.6, 6.7).

## Kết quả chính

| Kịch bản | Tốc độ đọc ứng dụng | Goodput | Giới hạn lý thuyết | Bộ đệm nhận bị chiếm |
|---|---|---|---|---|
| S1 đọc nhanh | 10 MB/s | 618 kB/s | 642 kB/s (B/RTT) | 0,5 % |
| S2 trung bình | 650 kB/s | 475 kB/s | 642 kB/s | 11 % |
| S3 đọc chậm | 100 kB/s | 99,5 kB/s | 100 kB/s (**bên nhận**) | 77 % |
| S4 tạm dừng đọc 5 s | 100 kB/s | 66 kB/s | – | 84 %, rwnd = 0 trong 4,9 s, 2 probe |

Mô tả mô hình, giả định, công thức chỉ tiêu và nhận xét chi tiết: [docs/MO_TA_KY_THUAT.md](docs/MO_TA_KY_THUAT.md).

| Biểu đồ | Nội dung |
|---|---|
| `fig06` | Goodput theo dung lượng bộ đệm nhận |
| `fig07` | Goodput theo RTT |
| `fig08` | Goodput và mức chiếm bộ đệm theo tốc độ đọc của ứng dụng |
| `fig09` | Goodput và số lần timeout theo tỷ lệ mất gói |
| `fig10` | Ứng dụng đọc theo cục: goodput và thời gian zero window |
| `fig11` | So sánh 4 kịch bản |
| `fig12` | Diễn biến in-flight / rwnd / bộ đệm theo thời gian – S3 |
| `fig13` | Zero window, probe, window update khi ứng dụng tạm dừng – S4 |

## Quy trình làm việc

Xem [docs/QUY_TRINH_GIT.md](docs/QUY_TRINH_GIT.md).

## Sản phẩm nộp (theo đề)

- [x] Báo cáo: [report/BaoCao_ET4230_De09_Nhom09.pdf](report/BaoCao_ET4230_De09_Nhom09.pdf) (bản Word cùng thư mục)
- [x] Mã nguồn + config + dữ liệu CSV + script vẽ (repo này)
- [x] Demo TCP thực: chương trình, ảnh chụp Wireshark ([demo/](demo/))
- [x] File bắt gói `demo/pcap/demo_zero_window.pcapng`, `demo/pcap/demo_2may.pcapng`
- [ ] Video demo 3–5 phút
- [x] Slide bảo vệ: [slides/](slides/)
- [x] Khai báo sử dụng AI: [docs/KHAI_BAO_AI.md](docs/KHAI_BAO_AI.md)
- [x] Nhật ký đóng góp: [docs/NHAT_KY_DONG_GOP.md](docs/NHAT_KY_DONG_GOP.md)
- File nén nộp: `bash scripts/make_submission.sh <ky> 09` → `ET4230_HK<ky>_N09_D09.zip`
