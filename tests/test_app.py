"""Exercise the actual Streamlit student/landlord workflow with separate sessions."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from roomcare import ai
from roomcare.aeat import MAX_ANSWER
from roomcare.db import get_store


APP = Path(__file__).resolve().parents[1] / "app.py"


@pytest.fixture
def app_environment(tmp_path, monkeypatch):
    database_url = f"sqlite:///{(tmp_path / 'ui-test.db').as_posix()}"
    for key, value in {
        "DATABASE_URL": database_url,
        "DEMO_MODE": "true",
        "GEMINI_API_KEY": "",
        "ADMIN_USERNAME": "chu-tro",
        "ADMIN_PASSWORD_HASH": "",
        "BUILDING_NAME": "Nhà trọ kiểm thử",
    }.items():
        monkeypatch.setenv(key, value)
    get_store.cache_clear()
    yield database_url
    get_store(database_url).engine.dispose()
    get_store.cache_clear()


def fresh_app():
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    assert not app.exception
    assert not app.error
    return app


def element(elements, label):
    matches = [item for item in elements if item.label == label]
    assert len(matches) == 1, f"Expected one {label!r}; got {[item.label for item in elements]}"
    return matches[0]


def click(app, label):
    element(app.button, label).click().run()
    assert not app.exception
    return app


def navigate(app, page):
    app.radio(key="navigation").set_value(page).run()
    assert not app.exception


def text_values(elements):
    return "\n".join(str(item.value) for item in elements)


def login(app, password="RoomCareDemo2026!"):
    navigate(app, "Chủ trọ")
    element(app.text_input, "Tên đăng nhập").set_value("chu-tro")
    element(app.text_input, "Mật khẩu").set_value(password)
    click(app, "Đăng nhập")


def test_student_to_landlord_to_fresh_tracking_session(app_environment):
    student = fresh_app()
    student.text_input(key="room_0").set_value("203")
    student.text_area(key="description_0").set_value("Có vấn đề trong phòng.")
    click(student, "Phân tích sự cố →")
    assert not student.error
    assert "Phân tích demo" in text_values(student.markdown)
    assert student.session_state["pending_issue"]["analysis"]["category"] == "Khác"
    element(student.text_area, "Câu trả lời của bạn").set_value("Vòi nước.").run()
    click(student, "Xác nhận & phân tích lại")
    assert student.session_state["pending_issue"]["analysis"]["category"] == "Nước"
    assert "Câu hỏi bổ sung 2/2" in text_values(student.markdown)
    assert "Bạn quan sát thấy hiện tượng gì cụ thể?" in text_values(student.markdown)
    element(student.text_area, "Câu trả lời của bạn").set_value("Nước nhỏ giọt ở đầu vòi trong nhà tắm từ tối qua.")
    click(student, "Gửi phiếu cho chủ trọ")
    assert not student.error
    receipt = student.session_state["receipt"]
    assert receipt["analysis"]["aeat"]["version"] == "aeat-v1.1"
    assert receipt["analysis"]["aeat"]["covered_fields"] == 4
    assert receipt["analysis"]["aeat"]["question_count"] == 2
    code, token = receipt["ticket_code"], receipt["tracking_token"]
    assert code in text_values(student.code)
    assert token in text_values(student.code)
    assert len(get_store(app_environment).list_tickets()) == 1

    # A new session cannot inspect the dashboard without authentication.
    landlord = fresh_app()
    login(landlord, "wrong-password")
    assert "mật khẩu không đúng" in text_values(landlord.error)
    assert not landlord.dataframe
    assert not landlord.metric
    assert code not in text_values(landlord.markdown)
    element(landlord.text_input, "Mật khẩu").set_value("RoomCareDemo2026!")
    click(landlord, "Đăng nhập")
    assert not landlord.error
    assert element(landlord.metric, "Tổng số phiếu").value == "1"
    assert code in landlord.dataframe[0].value["Mã phiếu"].tolist()
    element(landlord.selectbox, "Trạng thái mới").set_value("Đang xử lý")
    element(landlord.text_area, "Ghi chú cho sinh viên").set_value("Đã tiếp nhận, sẽ liên hệ thời gian kiểm tra.")
    click(landlord, "Lưu cập nhật")
    assert not landlord.error
    assert "Đã lưu cập nhật" in text_values(landlord.success)

    tracking = fresh_app()
    navigate(tracking, "Tra cứu phiếu")
    element(tracking.text_input, "Mã phiếu").set_value(code)
    element(tracking.text_input, "Khóa tra cứu").set_value("wrong-token-with-enough-length")
    click(tracking, "Tra cứu tình trạng")
    assert "Không tìm thấy phiếu" in text_values(tracking.error)
    assert not tracking.subheader
    element(tracking.text_input, "Khóa tra cứu").set_value(token)
    click(tracking, "Tra cứu tình trạng")
    assert not tracking.error
    assert code in text_values(tracking.subheader)
    assert "Đang xử lý" in text_values(tracking.markdown)
    assert "Kiểm tra thông tin (AEAT)" in text_values(tracking.markdown)
    assert "Đã tiếp nhận, sẽ liên hệ thời gian kiểm tra." in text_values(tracking.text)
    assert "Nước nhỏ giọt" in text_values(tracking.text)

    click(landlord, "Đăng xuất")
    assert not landlord.dataframe
    assert not landlord.metric
    assert element(landlord.text_input, "Mật khẩu")
    navigate(landlord, "Báo sự cố")
    navigate(landlord, "Chủ trọ")
    assert not landlord.dataframe


def test_demo_seed_is_idempotent_and_report_uses_seeded_records(app_environment):
    app = fresh_app()
    login(app)
    click(app, "Nạp dữ liệu demo")
    assert not app.error
    assert element(app.metric, "Tổng số phiếu").value == "8"
    click(app, "Nạp dữ liệu demo")
    assert element(app.metric, "Tổng số phiếu").value == "8"
    assert "Đã thêm 0 phiếu mẫu" in text_values(app.success)
    click(app, "Tạo báo cáo quản lý")
    assert not app.error
    report = app.session_state["management_report"]
    assert report["source"] == "demo"
    assert "8" in report["text"]
    assert "Báo cáo demo" in text_values(app.markdown)
    assert report["text"] in text_values(app.text)
    click(app, "Đăng xuất")
    assert "management_report" not in app.session_state
    assert report["text"] not in text_values(app.text)


def test_empty_submission_keeps_database_empty(app_environment):
    app = fresh_app()
    click(app, "Phân tích sự cố →")
    assert "nhập số phòng" in text_values(app.error)
    app.text_input(key="room_0").set_value("A101")
    click(app, "Phân tích sự cố →")
    assert "mô tả sự cố hoặc thêm một ảnh" in text_values(app.error)
    assert get_store(app_environment).list_tickets() == []


def test_dangerous_text_is_visible_in_student_review(app_environment):
    app = fresh_app()
    app.text_input(key="room_0").set_value("101")
    app.text_area(key="description_0").set_value("Ổ cắm có khói và mùi khét.")
    click(app, "Phân tích sự cố →")
    assert app.session_state["pending_issue"]["analysis"]["emergency"] is True
    assert "Có dấu hiệu nguy hiểm" in text_values(app.error)
    assert "Khẩn cấp" in text_values(app.markdown)
    assert get_store(app_environment).list_tickets() == []


def test_expired_admin_session_cannot_read_dashboard(app_environment):
    app = fresh_app()
    login(app)
    click(app, "Nạp dữ liệu demo")
    assert app.dataframe
    app.session_state["admin_until"] = 1
    app.run()
    assert not app.exception
    assert not app.dataframe
    assert not app.metric
    assert element(app.text_input, "Tên đăng nhập")


def test_maximum_form_text_can_be_saved_with_supplement(app_environment):
    app = fresh_app()
    app.text_input(key="room_0").set_value("A" * 30)
    app.text_area(key="description_0").set_value("Vòi nước " + "a" * (3000 - len("Vòi nước ")))
    click(app, "Phân tích sự cố →")
    element(app.text_area, "Câu trả lời của bạn").set_value("b" * MAX_ANSWER).run()
    click(app, "Xác nhận & phân tích lại")
    element(app.text_area, "Câu trả lời của bạn").set_value("c" * MAX_ANSWER)
    click(app, "Gửi phiếu cho chủ trọ")
    assert not app.error
    receipt = app.session_state["receipt"]
    assert len(receipt["description"]) <= 4000
    assert "b" * MAX_ANSWER in receipt["description"]
    assert "c" * MAX_ANSWER in receipt["description"]
    assert len(get_store(app_environment).list_tickets()) == 1


@pytest.mark.parametrize("button", ["Xác nhận & phân tích lại", "Không biết / bỏ qua câu này", "Gửi phiếu cho chủ trọ"])
def test_added_danger_escalates_without_sending_it_to_gemini(app_environment, monkeypatch, button):
    calls = []

    def fake_gemini(*args):
        calls.append(args)
        return {"category": "Điện", "priority": "Trung bình", "summary": "Đèn không sáng.", "follow_up_questions": [], "safe_advice": [], "emergency": False}

    monkeypatch.setenv("GEMINI_API_KEY", "test-only-key")
    monkeypatch.setattr(ai, "_gemini_json", fake_gemini)
    app = fresh_app()
    app.checkbox(key="consent_0").check()
    app.text_input(key="room_0").set_value("101")
    app.text_area(key="description_0").set_value("Đèn trong phòng không sáng.")
    click(app, "Phân tích sự cố →")
    assert app.session_state["pending_issue"]["analysis"]["source"] == "gemini"
    # This unaccented answer is detectable on its own even after an accented description.
    element(app.text_area, "Câu trả lời của bạn").set_value("chay").run()
    assert "Có dấu hiệu nguy hiểm" in text_values(app.error)
    click(app, button)
    if button != "Gửi phiếu cho chủ trọ":
        assert "Có dấu hiệu nguy hiểm" in text_values(app.error)
        assert not app.text_area
        click(app, "Gửi phiếu cho chủ trọ")
    assert not app.error
    receipt = app.session_state["receipt"]
    assert receipt["priority"] == "Khẩn cấp"
    assert receipt["analysis"]["emergency"] is True
    assert "chay" in receipt["description"]
    assert len(calls) == 1


def test_gemini_opt_out_reports_consent_state(app_environment, monkeypatch):
    def unexpected_call(*args):
        pytest.fail("Gemini was called without consent")

    monkeypatch.setenv("GEMINI_API_KEY", "test-only-key")
    monkeypatch.setattr(ai, "_gemini_json", unexpected_call)
    app = fresh_app()
    assert not app.checkbox(key="consent_0").value
    app.text_input(key="room_0").set_value("101")
    app.text_area(key="description_0").set_value("Đèn trong phòng không sáng.")
    click(app, "Phân tích sự cố →")
    assert "Bạn chưa đồng ý gửi dữ liệu tới Gemini" in text_values(app.caption)


def test_edit_keeps_original_draft_and_next_issue_starts_empty(app_environment):
    app = fresh_app()
    app.text_input(key="room_0").set_value("A101")
    app.text_area(key="description_0").set_value("Mạng Wi-Fi thường xuyên mất kết nối.")
    click(app, "Phân tích sự cố →")
    click(app, "Sửa mô tả")
    assert app.text_input(key="room_1").value == "A101"
    assert app.text_area(key="description_1").value == "Mạng Wi-Fi thường xuyên mất kết nối."
    app.session_state["last_analysis_at"] = 0
    click(app, "Phân tích sự cố →")
    click(app, "Gửi phiếu cho chủ trọ")
    assert not app.error
    click(app, "Báo một sự cố khác")
    assert app.text_input(key="room_2").value == ""
    assert app.text_area(key="description_2").value == ""
