from tcpfc.engine import Simulator
# ==========================================================================================
# KIỂM THỬ ENGINE (engine.py) – 4 test
#   1. Sự kiện chạy theo đúng thứ tự thời gian (dù ghi hẹn lộn xộn).
#   2. Hai sự kiện cùng giờ: hẹn ghi trước chạy trước (FIFO).
#   3. Hẹn đã hủy thì không chạy.
#   4. run(until=…) dừng đúng mốc thời gian.
# Mỗi test dùng log.append làm "hàm được hẹn": khi chạy, nó ghi một chữ vào danh sách log.
# ==========================================================================================


def test_events_run_in_time_order():
    sim, log = Simulator(), []
    sim.schedule(2.0, log.append, "b")     # hẹn "b" lúc 2 s (ghi trước)
    sim.schedule(1.0, log.append, "a")     # hẹn "a" lúc 1 s (ghi sau)
    sim.run()
    assert log == ["a", "b"] and sim.now == 2.0   # "a" vẫn chạy trước vì sớm hơn; đồng hồ dừng ở 2 s


def test_same_time_is_fifo():
    sim, log = Simulator(), []
    for x in "xyz":
        sim.schedule(1.0, log.append, x)   # 3 hẹn cùng lúc 1 s, ghi theo thứ tự x, y, z
    sim.run()
    assert log == list("xyz")              # chạy đúng thứ tự đã ghi


def test_cancel():
    sim, log = Simulator(), []
    h = sim.schedule(1.0, log.append, "no")
    sim.cancel(h)                          # hủy hẹn (giống tắt timer RTO khi ACK về)
    sim.run()
    assert log == []                       # hàm không được gọi


def test_run_until():
    sim, log = Simulator(), []
    sim.schedule(5.0, log.append, "late")  # hẹn lúc 5 s
    sim.run(until=1.0)                     # chỉ chạy tới 1 s
    assert log == [] and sim.now == 1.0    # hẹn chưa tới giờ nên chưa chạy; đồng hồ dừng ở 1 s
