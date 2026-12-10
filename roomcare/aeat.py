"""Adaptive evidence-aware triage: local coverage, not calibrated confidence."""
from __future__ import annotations
import re
import unicodedata

MAX_QUESTIONS = 2
MAX_ANSWER = 320
REVIEW_VERSION = "aeat-v1.1"

def fold(value: str) -> str:
    raw = unicodedata.normalize("NFD", value.casefold()).replace("đ", "d")
    return " ".join("".join(c for c in raw if unicodedata.category(c) != "Mn").split())

# Common Vietnamese function words that collapse into equipment cues once
# accents are removed (từ→tu "tủ", của→cua "cửa", bạn→ban "bàn", đó/do→do).
_FUNCTION_WORDS = re.compile(r"(?<!\w)(?:của|bạn|đó|do|đồ)(?!\w)")
_TU_FROM = re.compile(r"(?<!\w)từ(?!\w)")


def evidence_fold(value: str) -> str:
    """Fold for cue matching without letting function words count as evidence.

    Unaccented reports cannot be disambiguated and are folded unchanged.
    """
    if value.isascii():
        return fold(value)
    text = _FUNCTION_WORDS.sub(" ", unicodedata.normalize("NFC", value.casefold()))
    # Keep "từ" (from) as a time cue without it matching furniture "tủ".
    return fold(_TU_FROM.sub("tuu", text))


COMMON = {
    "symptom": ("Hiện tượng", r"\b(?:hong|loi|khong|mat|ro|ri|chay|nho giot|tac|nghet|nut|vo|long|gay|yeu|keu|nhap nhay|mui|khoi|tia lua|den do|bao do|dong nuoc|cham|ket|cup|chap chon)\b", "Bạn quan sát thấy hiện tượng gì cụ thể?"),
    "location": ("Vị trí", r"\b(?:duoi|tren|canh|gan|goc|nha tam|toilet|bep|ban cong|cua ra vao|tuong|tran|san|o cam|lavabo|bon rua)\b", "Sự cố xảy ra ở vị trí nào trong phòng?"),
    "onset": ("Thời điểm", r"\b(?:tuu? sang|sang nay|trua nay|chieu nay|toi qua|toi nay|dem qua|hom nay|hom qua|vua|tuu? luc|luc|bat dau|\d+\s*(?:gio|ngay|tuan|phut))\b", "Sự cố bắt đầu từ khi nào?"),
}
CATEGORY_FIELDS = {
    "Điện": ("Thiết bị / phạm vi mất điện", r"\b(?:o cam|bong den|den|cong tac|aptomat|cau dao|day dien|ca phong|toan phong|tat ca|mot o|mot thiet bi)\b", "Sự cố xảy ra ở một thiết bị/ổ cắm hay toàn bộ phòng?"),
    "Nước": ("Vị trí / kiểu rò nước", r"\b(?:voi|ong nuoc|ong thoat|bon cau|lavabo|bon rua|nho giot|chay thanh dong|tham|tran|san)\b", "Nước rò ở đâu, hoặc đang nhỏ giọt hay chảy thành dòng?"),
    "Điều hòa": ("Triệu chứng điều hòa", r"\b(?:khong mat|khong lanh|khong bat|khong chay|keu|nhap nhay|ma loi|chay nuoc|tu tat|mui)\b", "Điều hòa không mát, không bật được, báo lỗi hay chảy nước?"),
    "Internet": ("Phạm vi lỗi kết nối", r"\b(?:ca phong|tat ca|moi thiet bi|mot thiet bi|dien thoai|laptop|may tinh|hang xom|ca day|router|modem|wifi co)\b", "Mạng lỗi trên một thiết bị hay tất cả thiết bị/phòng xung quanh?"),
    "Nội thất": ("Vật dụng gặp lỗi", r"\b(?:giuong|ghe|tu|ban|cua|khoa|ban le|tuong|tran|san)\b", "Vật dụng nào gặp lỗi và đang có biểu hiện gì?"),
    "Khác": ("Thiết bị / khu vực", r"\b(?:thiet bi|nha tam|bep|ban cong|hanh lang|cua|tran|tuong|san)\b", "Thiết bị hoặc khu vực nào đang gặp vấn đề?"),
}
UNKNOWN = {"khong biet", "ko biet", "k biet", "khong ro", "ko ro", "k ro", "chua ro", "chua biet", "khong chac", "chua chac", "khong xac dinh", "bo qua", "n/a", "?"}
UNKNOWN_ANSWER = re.compile(
    r"(?:(?:em|minh|toi) )?(?:" + "|".join(re.escape(answer) for answer in sorted(UNKNOWN))
    + r")(?: (?:dau|nua))?(?: a)?"
)

def known_answer(value: str) -> bool:
    cleaned = fold(value).strip(" .!?;,")
    return len(cleaned) > 1 and not UNKNOWN_ANSWER.fullmatch(cleaned)

def compose_description(description: str, answers: list[dict], *, include_labels: bool = True) -> str:
    pieces = [description.strip()]
    for answer in answers[:MAX_QUESTIONS]:
        value = str(answer.get("answer") or "").strip()[:MAX_ANSWER]
        if value:
            pieces.append(f"Bổ sung ({answer['label']}): {value}" if include_labels else value)
    return "\n\n".join(part for part in pieces if part)

def assess(description: str, analysis: dict, answers: list[dict] | None = None) -> dict:
    answers = list(answers or [])[:MAX_QUESTIONS]
    category = analysis.get("category", "Khác")
    category = category if category in CATEGORY_FIELDS else "Khác"
    rules = {"specific": CATEGORY_FIELDS[category], **COMMON}
    normalized = evidence_fold(description)
    evidence = {}
    for key, (label, pattern, _) in rules.items():
        match = re.search(pattern, normalized)
        if match:
            evidence[key] = {"label": label, "source": "description_cue", "cue": match.group()}
    attempted = set()
    for answer in answers:
        field = answer.get("field")
        applies_to_field = field in rules and (field != "specific" or answer.get("category") == category)
        if applies_to_field:
            attempted.add(field)
        value = str(answer.get("answer") or "").strip()[:MAX_ANSWER]
        if not known_answer(value):
            continue
        if applies_to_field:
            evidence[field] = {"label": rules[field][0], "source": "user_answer", "cue": value}
        normalized_answer = evidence_fold(value)
        for key, (label, pattern, _) in rules.items():
            if key not in evidence and re.search(pattern, normalized_answer):
                evidence[key] = {"label": label, "source": "user_answer", "cue": value}
    missing = [key for key in rules if key not in evidence]
    emergency = bool(analysis.get("emergency") or analysis.get("priority") == "Khẩn cấp")
    candidates = [key for key in missing if key not in attempted]
    next_question = None
    if candidates and len(answers) < MAX_QUESTIONS and not emergency:
        key = candidates[0]
        label, _, question = rules[key]
        next_question = {"field": key, "label": label, "question": question, "category": category}
    return {
        "version": REVIEW_VERSION, "category": category,
        "evidence": evidence, "missing_fields": [rules[k][0] for k in missing],
        "covered_fields": len(evidence), "required_fields": len(rules),
        "question_count": len(answers), "question_budget": MAX_QUESTIONS,
        "next_question": next_question, "requires_human_review": bool(missing or emergency),
        "emergency": emergency,
    }
