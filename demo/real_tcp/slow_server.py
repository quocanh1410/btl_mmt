"""Server TCP đọc chậm – tạo hiện tượng zero window (chạy trên MÁY NHẬN).

Ví dụ:
    python slow_server.py --port 5000 --rcvbuf 8192 --read-size 1024 --read-interval 0.05 --pause 10

Ý nghĩa tham số:
    --rcvbuf         kích thước bộ đệm nhận (byte) – nhỏ thì dễ đầy (Linux tự nhân đôi giá trị này)
    --read-size      mỗi lần ứng dụng đọc bao nhiêu byte
    --read-interval  nghỉ bao lâu giữa hai lần đọc (giây)  -> tốc độ đọc ≈ read-size / read-interval
    --pause          không đọc gì trong N giây đầu (để bộ đệm chắc chắn đầy -> thấy rõ probe)
    --log            file CSV ghi (thời gian, số byte đã đọc)
"""
# ==========================================================================================
# CHƯƠNG TRÌNH NÀY LÀM GÌ?  (demo TCP THẬT – tương ứng "bên nhận + ứng dụng đọc" trong mô phỏng)
# ------------------------------------------------------------------------------------------
#   --rcvbuf          ~ B (bộ đệm nhận)            -> đặt nhỏ để dễ đầy
#   --read-size / --read-interval  ~ R_app        -> ứng dụng đọc chậm
#   --pause           ~ kịch bản S4 (ngừng đọc)   -> bộ đệm đầy, TCP báo Win=0, máy gửi gửi probe
# Hệ điều hành tự lo phần TCP (rwnd, probe, window update); chương trình chỉ cần ĐỌC CHẬM.
# ==========================================================================================
import argparse      # đọc tham số dòng lệnh
import csv           # ghi file log dạng CSV
import socket        # thư viện mạng
import time          # đo thời gian, tạm dừng


def main() -> None:
    # Khai báo các tham số dòng lệnh (ý nghĩa xem phần đầu file)
    ap = argparse.ArgumentParser(description="Server TCP đọc chậm")
    ap.add_argument("--host", default="0.0.0.0")                 # 0.0.0.0 = nhận kết nối trên mọi card mạng
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--rcvbuf", type=int, default=8192)
    ap.add_argument("--read-size", type=int, default=1024)
    ap.add_argument("--read-interval", type=float, default=0.05)
    ap.add_argument("--pause", type=float, default=0.0)
    ap.add_argument("--log", default="server_log.csv")
    a = ap.parse_args()

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)           # tạo socket TCP
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)        # cho phép chạy lại ngay trên cùng cổng
    # Phải đặt SO_RCVBUF TRƯỚC listen() để socket được accept kế thừa (và cửa sổ ban đầu nhỏ)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, a.rcvbuf)    # ĐẶT KÍCH THƯỚC BỘ ĐỆM NHẬN (= B)
    srv.bind((a.host, a.port))                                       # gắn vào địa chỉ + cổng
    srv.listen(1)                                                    # bắt đầu chờ kết nối (tối đa 1 hàng chờ)
    real = srv.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)       # kích thước bộ đệm hệ điều hành thực sự cấp
    rate = a.read_size / a.read_interval if a.read_interval > 0 else float("inf")   # tốc độ đọc dự kiến (byte/s)
    print(f"[server] lắng nghe {a.host}:{a.port} | SO_RCVBUF yêu cầu={a.rcvbuf} B, thực tế={real} B")
    print(f"[server] ứng dụng đọc {a.read_size} B mỗi {a.read_interval}s ≈ {rate/1024:.1f} KB/s, "
          f"tạm dừng đọc {a.pause}s đầu")

    conn, addr = srv.accept()                                        # chờ tới khi client kết nối
    print(f"[server] kết nối từ {addr[0]}:{addr[1]}")
    t0 = time.time()                                                 # mốc bắt đầu
    total = 0                                                        # tổng byte đã đọc
    with open(a.log, "w", newline="", encoding="utf-8") as f:        # mở file log
        w = csv.writer(f)
        w.writerow(["time_s", "bytes_read_total"])                   # dòng tiêu đề
        if a.pause > 0:
            print(f"[server] KHÔNG đọc trong {a.pause}s -> bộ đệm sẽ đầy, quan sát ZeroWindow / probe")
            time.sleep(a.pause)                                      # NGỪNG ĐỌC: bộ đệm đầy -> TCP báo Win=0
        last_print = 0.0
        while True:
            data = conn.recv(a.read_size)                            # ĐỌC tối đa read-size byte ra khỏi bộ đệm nhận
            if not data:
                break                                                # client đã đóng kết nối và hết dữ liệu -> thoát
            total += len(data)
            t = time.time() - t0
            w.writerow([f"{t:.4f}", total])                          # ghi log
            if t - last_print >= 1.0:                                # mỗi giây in tiến độ
                print(f"[server] t={t:6.1f}s  đã đọc {total/1024:9.1f} KB")
                last_print = t
            if a.read_interval > 0:
                time.sleep(a.read_interval)                          # NGHỈ giữa hai lần đọc -> ứng dụng đọc chậm
    dt = time.time() - t0
    print(f"[server] xong: {total} B trong {dt:.2f}s -> tốc độ đọc trung bình {total/dt/1024:.1f} KB/s")
    print(f"[server] log: {a.log}")
    conn.close()                                                     # đóng kết nối với client
    srv.close()                                                      # đóng socket lắng nghe


if __name__ == "__main__":
    main()   # chỉ chạy main() khi file được chạy trực tiếp
