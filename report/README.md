# Báo cáo – Đề 09: TCP flow control

| Tệp | Nội dung |
|---|---|
| `BaoCao_ET4230_De09_Nhom09.pdf` | Báo cáo bài tập lớn (bản PDF) |
| `BaoCao_ET4230_De09_Nhom09.docx` | Báo cáo bài tập lớn (bản Word) |

Cấu trúc báo cáo:

| Chương | Nội dung | Nguồn trong kho mã |
|---|---|---|
| 1 | Mục tiêu, phạm vi, phân công (Bảng 1.1) | `docs/PHAN_CONG.md` |
| 2 | Cơ sở lý thuyết: seq/ACK, rwnd, cửa sổ trượt, zero window, SWS, RTO, giới hạn goodput | – |
| 3 | Mô hình và kiến trúc mô phỏng, giả định, kiểm thử | `src/tcpfc/`, `tests/`, `docs/MO_TA_KY_THUAT.md` |
| 4 | Thiết kế thí nghiệm: tham số, 4 kịch bản, 5 nhóm quét, chỉ tiêu | `configs/` |
| 5 | Kết quả (Hình 5.1 – 5.8) | `results/summary.csv`, `plots/fig06…fig13` |
| 6 | Phân tích; đối chiếu TCP thực một máy (6.6) và hai máy (6.7) | `demo/` |
| 7–8 | Hạn chế, hướng phát triển, kết luận | – |
| Phụ lục A | Hướng dẫn cài đặt và chạy lại | `README.md` |
| Phụ lục B | Khai báo sử dụng AI | `docs/KHAI_BAO_AI.md` |

Mọi số liệu trong Chương 5 chạy lại được bằng `python scripts/run_all.py`; số liệu mục 6.6 và 6.7 lấy từ
`demo/pcap/demo_zero_window.pcapng` và `demo/pcap/demo_2may.pcapng`.
