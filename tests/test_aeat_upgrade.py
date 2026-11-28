"""Regression tests for AEAT coverage and bounded clarification."""
from roomcare.aeat import assess, compose_description, MAX_QUESTIONS

def analysis(category="Nước", emergency=False):
    return {"category": category, "priority": "Khẩn cấp" if emergency else "Trung bình", "emergency": emergency}

def test_clear_water_report():
    r = assess("Vòi dưới bồn rửa bị rò nước từ sáng", analysis())
    assert r["covered_fields"] == 4 and r["next_question"] is None

def test_vague_question_is_adaptive():
    r = assess("Phòng có vấn đề", analysis("Internet"))
    assert r["next_question"]["field"] == "specific"
    assert "thiết bị" in r["next_question"]["question"]

def test_answer_fills_field_and_moves_to_next():
    first = assess("Mạng lỗi", analysis("Internet"))
    q = first["next_question"]
    second = assess("Mạng lỗi", analysis("Internet"), [{**q, "answer": "Tất cả thiết bị"}])
    assert second["evidence"]["specific"]["source"] == "user_answer"
    assert second["next_question"]["field"] != q["field"]

def test_unknown_does_not_fill_or_repeat():
    r = assess("Phòng có vấn đề", analysis())
    q = r["next_question"]
    result = assess("Phòng có vấn đề", analysis(), [{**q, "answer": "Không biết"}])
    assert q["field"] not in result["evidence"]
    assert result["next_question"]["field"] != q["field"]

def test_two_question_limit_even_if_still_incomplete():
    desc = "Có vấn đề"
    answers = []
    for _ in range(MAX_QUESTIONS):
        q = assess(desc, analysis(), answers)["next_question"]
        answers.append({**q, "answer": "Chưa rõ"})
    r = assess(desc, analysis(), answers)
    assert r["next_question"] is None and r["requires_human_review"]
    assert r["question_count"] == 2

def test_emergency_skips_clarification():
    r = assess("Ổ điện bốc khói", analysis("Điện", True))
    assert r["emergency"] and r["next_question"] is None

def test_image_only_never_claims_complete():
    r = assess("", analysis("Điều hòa"))
    assert r["covered_fields"] == 0 and r["requires_human_review"]

def test_preserve_label_when_composing_answer():
    q = assess("Mạng lỗi", analysis("Internet"))["next_question"]
    assert "Bổ sung" in compose_description("Mạng lỗi", [{**q, "answer": "Tất cả"}])

def test_budget_survives_category_change():
    q1 = assess("Có lỗi", analysis("Internet"))["next_question"]
    q2 = assess("Có lỗi", analysis("Nước"), [{**q1, "answer": "Một thiết bị"}])["next_question"]
    r = assess("Có lỗi", analysis("Điều hòa"), [{**q1, "answer": "Một thiết bị"}, {**q2, "answer": "Chưa rõ"}])
    assert r["question_count"] == 2 and r["next_question"] is None
