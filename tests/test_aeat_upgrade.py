"""Regression tests for AEAT coverage and bounded clarification."""
import pytest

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

@pytest.mark.parametrize("answer", ["", "Không biết", "Em không rõ ạ."])
def test_unknown_does_not_fill_or_repeat(answer):
    r = assess("Phòng có vấn đề", analysis())
    q = r["next_question"]
    result = assess("Phòng có vấn đề", analysis(), [{**q, "answer": answer}])
    assert not result["evidence"]
    assert q["label"] in result["missing_fields"]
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
    answers = [{**q, "answer": "Tất cả"}]
    assert compose_description("Mạng lỗi", answers) == f"Mạng lỗi\n\nBổ sung ({q['label']}): Tất cả"
    assert compose_description("Mạng lỗi", answers, include_labels=False) == "Mạng lỗi\n\nTất cả"


def test_one_answer_can_cover_other_fields_after_category_changes():
    description = "Có vấn đề trong phòng."
    first_question = assess(description, analysis("Khác"))["next_question"]
    answers = [{**first_question, "answer": "Vòi nước."}]
    first_review = assess(description, analysis("Nước"), answers)
    assert set(first_review["evidence"]) == {"specific"}
    assert first_review["next_question"]["field"] == "symptom"
    answers.append({**first_review["next_question"], "answer": "Nước nhỏ giọt ở đầu vòi trong nhà tắm từ tối qua."})
    final_review = assess(description, analysis("Nước"), answers)
    assert final_review["covered_fields"] == 4
    assert all(field["source"] == "user_answer" for field in final_review["evidence"].values())
    assert not final_review["missing_fields"]
    assert final_review["next_question"] is None


def test_old_question_label_is_never_credited_as_evidence():
    description = "Có vấn đề trong phòng."
    question = assess(description, analysis("Nước"))["next_question"]
    review = assess(description, analysis("Điện"), [{**question, "answer": "Trong nhà tắm."}])
    assert set(review["evidence"]) == {"location"}

def test_budget_survives_category_change():
    q1 = assess("Có lỗi", analysis("Internet"))["next_question"]
    q2 = assess("Có lỗi", analysis("Nước"), [{**q1, "answer": "Một thiết bị"}])["next_question"]
    r = assess("Có lỗi", analysis("Điều hòa"), [{**q1, "answer": "Một thiết bị"}, {**q2, "answer": "Chưa rõ"}])
    assert r["question_count"] == 2 and r["next_question"] is None


def test_function_words_are_not_evidence():
    r = assess("Đồ của bạn để đó", analysis("Nội thất"))
    assert "specific" not in r["evidence"] and "symptom" not in r["evidence"]


def test_because_is_not_a_symptom():
    r = assess("Mạng từ hôm qua do router", analysis("Internet"))
    assert "symptom" not in r["evidence"]
    assert r["evidence"]["onset"]["cue"] == "hom qua"


def test_slow_network_is_a_symptom():
    assert "symptom" in assess("Mạng chậm", analysis("Internet"))["evidence"]
