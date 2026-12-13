import pytest
# ==========================================================================================
# conftest.py – file cấu hình chung mà pytest tự đọc trước khi chạy các test.
# Ở đây chỉ có một quy ước: test nào gắn nhãn @pytest.mark.todo (chức năng chưa làm xong)
# thì được coi là "xfail" – được phép thất bại, không làm hỏng kết quả chung.
# Hiện tại cả 26 test đều đã bỏ nhãn todo, tức là tất cả đều BẮT BUỘC phải pass.
# ==========================================================================================


def pytest_collection_modifyitems(items):
    """Test gắn @pytest.mark.todo được coi là xfail (không làm đỏ CI).
    Khi hiện thực xong, BỎ marker todo để test trở thành bắt buộc."""
    for item in items:                                   # duyệt qua từng test pytest tìm được
        if item.get_closest_marker("todo"):              # test này có nhãn "todo" không?
            item.add_marker(pytest.mark.xfail(reason="chưa hiện thực", strict=False))   # có -> cho phép thất bại
