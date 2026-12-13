"""Mô phỏng TCP flow control (sliding window + receiver window) – ET4230 Đề 09."""
# ==========================================================================================
# TỔNG QUAN PACKAGE tcpfc
# ------------------------------------------------------------------------------------------
# File __init__.py biến thư mục tcpfc thành một "package" Python. Nhờ có file này, ở nơi khác
# có thể viết:   from tcpfc.simulation import run
#
# Package gồm 7 file, mỗi file là một khối trong sơ đồ hệ thống:
#   segment.py    – 2 loại gói tin: Segment (dữ liệu) và Ack (xác nhận, mang rwnd)
#   engine.py     – "đồng hồ + sổ hẹn": quyết định việc gì xảy ra lúc nào
#   channel.py    – đường truyền: trễ, băng thông, mất gói
#   sender.py     – bên gửi: cửa sổ trượt, timer RTO, persist timer + probe
#   receiver.py   – bên nhận: bộ đệm, tính rwnd, ứng dụng đọc, window update
#   metrics.py    – ghi số liệu, tính goodput, % bộ đệm, số lần zero window…
#   simulation.py – lắp tất cả lại và chạy một lần mô phỏng
#
# Đường đi của dữ liệu:
#   Sender --Segment--> Channel --(trễ RTT/2)--> Receiver --> bộ đệm --> ứng dụng đọc
#   Sender <---Ack (kèm rwnd)--- Channel <--(trễ RTT/2)-- Receiver
# ==========================================================================================

__version__ = "0.1.0"  # số phiên bản của package (chỉ để ghi nhận, không ảnh hưởng gì tới mô phỏng)
