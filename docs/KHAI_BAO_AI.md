# Khai báo sử dụng AI tạo sinh

Theo quy định của học phần, nhóm khai báo việc sử dụng công cụ AI tạo sinh như sau
(trùng với Phụ lục B, Bảng B.1 của báo cáo). Nhóm chịu trách nhiệm hiểu, kiểm thử và bảo vệ
mọi mã nguồn và kết quả; không có dữ liệu hay kết quả nào được tạo giả.

| Công cụ | Nội dung hỗ trợ | Phần liên quan | Cách nhóm kiểm tra lại |
|---|---|---|---|
| Claude (Anthropic) | Dựng khung kho mã và phân công; viết mã nguồn mô phỏng, kiểm thử, script thí nghiệm và vẽ biểu đồ; chương trình demo TCP thực; vẽ sơ đồ và lưu đồ; tài liệu mô tả kỹ thuật | `src/tcpfc/`, `tests/`, `scripts/`, `configs/`, `demo/`, `docs/` (mô tả kỹ thuật), các hình 2.1 đến 3.4 | Chạy lại 26 kiểm thử đơn vị (mục 3.7), gồm các kiểm thử biên: bên gửi không vượt rwnd, rwnd = 0 thì gửi probe, hết RTO thì gửi lại từ `snd_una`, bên nhận giảm rwnd khi bộ đệm đầy, gửi window update sau khi ứng dụng đọc, bộ đệm không bao giờ tràn. Chạy lại toàn bộ các lần chạy trên bản sao sạch và đối chiếu kết quả với giới hạn lý thuyết ở mục 2.8. Từng thành viên tự chạy `trace.py` và bắt gói Wireshark cho phần demo thực. |
| Claude (Anthropic) | Rà soát và chỉnh sửa báo cáo; soạn mục 6.6, 6.7 và một số đoạn giải thích (mục 6.4) | Chương 1 đến 8, Phụ lục A và B | Đã đọc lại các đoạn được chỉnh sửa và đối chiếu số liệu mục 6.6, 6.7 với hai tệp bắt gói. |

Số liệu trong mục 6.6 và 6.7 là số đo thật từ hai lần bắt gói của nhóm
(`demo/pcap/demo_zero_window.pcapng`, `demo/pcap/demo_2may.pcapng`).
