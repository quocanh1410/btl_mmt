# Demo TCP thực + Wireshark

Mục đích: quan sát **flow control của TCP thực** (không phải mô phỏng). Bên nhận đọc chậm hoặc ngừng đọc
làm bộ đệm đầy; Wireshark hiện **TCP ZeroWindow**, **TCP ZeroWindowProbe**, **TCP Window Update**.
Kết quả được dùng để đối chiếu với mô phỏng ở báo cáo **mục 6.6** (một máy) và **mục 6.7** (hai máy).

Chương trình chỉ dùng thư viện chuẩn Python 3 – chạy được trên Windows, Linux, macOS.

| File | Vai trò |
|---|---|
| `real_tcp/slow_server.py` | **Bên nhận**: bộ đệm nhận nhỏ (`--rcvbuf`), đọc chậm (`--read-size`, `--read-interval`), ngừng đọc (`--pause`) |
| `real_tcp/fast_client.py` | **Bên gửi**: gửi dữ liệu nhanh nhất có thể |
| `pcap/demo_zero_window.pcapng` | Tệp bắt gói chạy một máy qua loopback (báo cáo mục 6.6) |
| `pcap/demo_2may.pcapng` | Tệp bắt gói chạy hai máy qua Wi-Fi (báo cáo mục 6.7) |
| `screenshots/` | Ảnh Wireshark dùng trong báo cáo (Hình 6.1 – 6.5) |

Trong hai tệp bắt gói, gói không thuộc cổng 5000 được thay bằng gói rỗng và bản ghi tên tiến trình được bỏ
để tránh lộ dữ liệu cá nhân; nội dung, số thứ tự và thời điểm của các gói cổng 5000 giữ nguyên.

---

## 1. Chuẩn bị

1. Cài **Python 3** (kiểm tra: `python --version`).
2. Cài **Wireshark** (https://www.wireshark.org/download.html, miễn phí). Khi cài Npcap, **tick
   "Support loopback traffic"** để bắt được gói trên 127.0.0.1.
3. Tải kho mã: `git clone https://github.com/quocanh1410/btl_mmt.git`, hoặc tải ZIP
   (PowerShell: `Invoke-WebRequest https://github.com/quocanh1410/btl_mmt/archive/refs/heads/main.zip -OutFile btl_mmt.zip`
   rồi `Expand-Archive btl_mmt.zip -DestinationPath .`).

## 2. Cách 1 – Một máy qua loopback (báo cáo mục 6.6)

1. Wireshark → nhấp đúp **Adapter for loopback traffic capture** (Linux: `lo`).
2. Cửa sổ dòng lệnh thứ nhất – bên nhận (bộ đệm 8 KiB, ngừng đọc 10 s, sau đó đọc 4 096 B mỗi 10 ms):
   ```
   cd btl_mmt/demo/real_tcp
   python slow_server.py --host 127.0.0.1 --rcvbuf 8192 --read-size 4096 --read-interval 0.01 --pause 10
   ```
3. Cửa sổ dòng lệnh thứ hai – bên gửi:
   ```
   cd btl_mmt/demo/real_tcp
   python fast_client.py --host 127.0.0.1 --bytes 300000
   ```
4. Client in `[client] xong` (khoảng 11 s) → bấm **Stop** trong Wireshark.

## 3. Cách 2 – Hai máy qua Wi-Fi (báo cáo mục 6.7)

1. Hai máy cùng một mạng (Wi-Fi trường thường chặn hai máy nói chuyện với nhau → dùng **điểm phát Wi-Fi của
   điện thoại**). Xem IP máy nhận: Windows `ipconfig`, Linux `ip a`.
2. Mở cổng 5000 trên máy nhận. Windows (PowerShell Admin):
   `netsh advfirewall firewall add rule name="tcp-demo" dir=in action=allow protocol=TCP localport=5000`;
   Linux: `sudo ufw allow 5000/tcp`. Gỡ quy tắc sau khi thử xong.
3. Máy gửi: Wireshark bắt trên card Wi-Fi.
4. Máy nhận: `python slow_server.py --rcvbuf 8192 --read-size 4096 --read-interval 0.01 --pause 10`
5. Máy gửi: `python fast_client.py --host <IP máy nhận> --bytes 300000`

## 4. Lọc gói trong Wireshark (một bộ lọc duy nhất)

```
tcp.port == 5000 && (tcp.len > 0 || tcp.analysis.zero_window || tcp.analysis.zero_window_probe_ack || tcp.analysis.window_update)
```

Bộ lọc hiện đủ: gói dữ liệu của bên gửi (kể cả probe 1 byte), ZeroWindow, ProbeAck và Window Update.
Đầu danh sách là các gói gửi ồ ạt lúc bắt đầu – cuộn tới dòng `[TCP ZeroWindow]` đầu tiên.

- **Statistics → TCP Stream Graphs → Window Scaling** (chọn một gói từ cổng 5000 trước): đồ thị cửa sổ nhận
  theo thời gian, so sánh trực tiếp với Hình 5.8 (mô phỏng S4).
- Wireshark có thể gán nhầm cổng 5000 cho giao thức khác (IPA hoặc RSL tùy phiên bản) và ghi
  `[Malformed Packet]`. Đó vẫn là gói TCP bình thường. Muốn sửa: chuột phải gói → **Decode As…** →
  Current = **(none)**.
- Lưu tệp: **File → Save As** → `demo/pcap/…pcapng`; ảnh → `demo/screenshots/`.

## 5. Kết quả đo được (chi tiết ở báo cáo mục 6.6, 6.7)

| Đại lượng | Một máy (loopback) | Hai máy (Wi-Fi) |
|---|---|---|
| RTT, trung vị | không đo | 9,9 ms |
| Byte được xác nhận trước khi Win = 0 | 24 576 | 21 332 |
| Khoảng chờ probe 1 / 2 / 3 (s) | 0,31 / 0,61 / 1,22 | 0,31 / 0,62 / 1,27 |
| Khoảng chờ probe 4 / 5 (s) | 2,41 / 4,81 | không xảy ra |
| Từ ZeroWindow đến Window Update | 10,02 s | 4,79 s |
| Số lần Win = 0 sau khi đọc lại | 33 | 4 |
| Tốc độ sau khi đọc lại | ~389 kB/s | ~387 kB/s |

Môi trường: Windows 11 25H2 (máy gửi), Windows 10 Pro 22H2 (máy nhận ở cách 2), Wireshark 5.0.1, Npcap 1.89,
Python 3.13.17.

Đọc kết quả:
1. **ZeroWindow** (Win = 0): bộ đệm bên nhận đầy, bên gửi dừng.
2. **ZeroWindowProbe** (Len = 1) + **ZeroWindowProbeAck** (Win = 0): persist timer, khoảng chờ **gấp đôi** mỗi lần.
3. **Window Update** (Win = 8192) → **Window Full** (bên gửi gửi đúng 8 192 B) → **ZeroWindow**, lặp lại
   khoảng 21 ms một chu kỳ: tốc độ truyền bằng tốc độ ứng dụng đọc – **bên nhận là nút cổ chai**.

## 6. Thí nghiệm thêm (tùy chọn)

```bash
# Ứng dụng đọc nhanh – đối chứng, không có zero window
python slow_server.py --rcvbuf 65536 --read-size 65536 --read-interval 0
python fast_client.py --host <IP> --bytes 5000000

# Ứng dụng đọc chậm ~20 KB/s – goodput client ≈ 20 KB/s dù mạng nhanh hơn nhiều
python slow_server.py --rcvbuf 8192 --read-size 1024 --read-interval 0.05
python fast_client.py --host <IP> --bytes 500000
```

Linux, thêm trễ / mất gói trên máy gửi: `sudo tc qdisc add dev wlan0 root netem delay 50ms loss 1%`
(gỡ: `sudo tc qdisc del dev wlan0 root`).

## Lưu ý khi so sánh với mô phỏng
- Hệ điều hành có quy tắc riêng về `SO_RCVBUF` (Linux nhân đôi giá trị; Windows trong lần chạy một máy đã
  nhận 24 576 B trước khi báo Win = 0). Vì vậy chỉ so sánh **định tính**: có zero window không, probe có
  nhân đôi không, tốc độ có bám tốc độ đọc không.
- Probe: Windows gửi 1 byte dữ liệu kế tiếp, Linux gửi 0 byte với seq lùi 1 (Wireshark ghi Keep-Alive),
  mô phỏng gửi 1 byte cũ. Cùng mục đích: buộc bên nhận trả ACK kèm rwnd.
- TCP thực còn có điều khiển tắc nghẽn, delayed ACK, Nagle…; mô phỏng chỉ giữ điều khiển luồng.
