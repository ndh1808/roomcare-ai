"""RoomCare AI — a small, Vietnamese-first student maintenance desk."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone, timedelta
import html
import json
import secrets
import time
import uuid

import pandas as pd
import streamlit as st

from roomcare.ai import CATEGORIES, PRIORITIES, analyze_issue, enforce_safety, generate_report, detect_emergency
from roomcare.aeat import assess, compose_description, MAX_ANSWER, MAX_QUESTIONS, REVIEW_VERSION
from roomcare.config import load_settings
from roomcare.db import get_store
from roomcare.images import validate_image
from roomcare.security import authenticate

st.set_page_config(page_title="RoomCare AI · Chăm chút nơi bạn ở", page_icon="🏡", layout="wide")
STATUSES = ("Đã gửi", "Đang xử lý", "Hoàn thành")
VN_TZ = timezone(timedelta(hours=7))


def display_time(value):
    try:
        date = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        return date.astimezone(VN_TZ).strftime("%d/%m/%Y · %H:%M")
    except (TypeError, ValueError):
        return str(value)


CATEGORY_ICONS = {"Điện": "⚡", "Nước": "💧", "Điều hòa": "❄️", "Internet": "📶", "Nội thất": "🪑", "Khác": "🔧"}
PRIORITY_DOTS = {"Khẩn cấp": "🔴", "Cao": "🟠", "Trung bình": "🟡", "Thấp": "🟢"}
PILL_CLASSES = {
    "Khẩn cấp": "rc-pill rc-pill--urgent", "Cao": "rc-pill rc-pill--high",
    "Trung bình": "rc-pill rc-pill--medium", "Thấp": "rc-pill rc-pill--low",
    "Đã gửi": "rc-pill rc-pill--sent", "Đang xử lý": "rc-pill rc-pill--progress", "Hoàn thành": "rc-pill rc-pill--done",
    "Gemini AI": "rc-pill rc-pill--muted", "Phân tích demo": "rc-pill rc-pill--muted", "Báo cáo demo": "rc-pill rc-pill--muted",
}


def styling():
    st.markdown("""<style>
    @import url('https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700;800&display=swap');
    :root{--rc-green:#136A51;--rc-green-dark:#0E4F3D;--rc-ink:#1C3530;--rc-muted:#5F736C;--rc-line:#DCE6DF;--rc-soft:#EAF3EE;--rc-bg:#F4F7F5;}
    html,body,[class*="css"],.stApp,button,input,textarea,select{font-family:'Be Vietnam Pro',sans-serif;}
    .stApp{background:var(--rc-bg);color:var(--rc-ink);}
    header[data-testid="stHeader"]{background:transparent;box-shadow:none;}
    .block-container{max-width:1120px;padding-top:3.6rem;padding-bottom:3rem;}
    h1,h2,h3{letter-spacing:-.03em;color:#143B32;}
    h1{font-size:2.5rem!important;line-height:1.18!important;font-weight:800!important;}
    h3{font-size:1.35rem!important;}
    p,li,label,[data-testid="stMarkdownContainer"]{font-size:1rem;}
    [data-testid="stText"],[data-testid="stText"] div{font-family:'Be Vietnam Pro',sans-serif!important;font-size:1rem;line-height:1.65;white-space:pre-wrap;color:var(--rc-ink);}
    [data-testid="stCaptionContainer"]{color:var(--rc-muted);}

    /* Brand bar */
    .rc-top{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:6px;}
    .rc-brand{display:flex;align-items:center;gap:10px;font-size:1.3rem;font-weight:800;color:var(--rc-green);letter-spacing:-.5px;}
    .rc-logo{width:36px;height:36px;border-radius:11px;background:var(--rc-green);color:white;display:grid;place-items:center;font-size:1.1rem;}
    .rc-brand small{display:block;font-size:.68rem;letter-spacing:1.6px;font-weight:600;color:var(--rc-muted);margin-top:1px;}
    .rc-badge{font-size:.75rem;font-weight:600;color:#7A5B12;background:#FFF4D6;border:1px solid #F3DFA6;padding:5px 11px;border-radius:999px;}

    /* Navigation as segmented tabs */
    div[data-testid="stRadio"]{margin:12px 0 4px;}
    div[data-testid="stRadioGroup"]{gap:4px!important;background:white;border:1px solid var(--rc-line);border-radius:14px;padding:5px;display:inline-flex!important;flex-wrap:nowrap;box-shadow:0 1px 2px rgba(20,59,50,.04);}
    label[data-testid="stRadioOption"]{margin:0!important;padding:9px 18px;border-radius:10px;cursor:pointer;transition:background .15s;}
    label[data-testid="stRadioOption"]:hover{background:var(--rc-soft);}
    label[data-testid="stRadioOption"]>div>div:first-child{display:none!important;}
    label[data-testid="stRadioOption"] p{font-weight:600;color:var(--rc-muted);font-size:.95rem;margin:0;white-space:nowrap;}
    label[data-testid="stRadioOption"][data-selected="true"]{background:var(--rc-green);}
    label[data-testid="stRadioOption"][data-selected="true"] p{color:white;}

    /* Hero and stepper */
    .rc-hero{background:linear-gradient(135deg,#E3F0E7 0%,#EEF5EF 60%,#F7FAF6 100%);padding:34px 38px;border-radius:24px;margin:18px 0 26px;border:1px solid #D3E4D8;}
    .rc-eyebrow{font-size:.72rem;font-weight:700;letter-spacing:2px;color:#3F735B;margin-bottom:12px;}
    .rc-hero h1{margin:0 0 12px;padding:0;}
    .rc-hero p{max-width:620px;font-size:1.05rem;line-height:1.75;color:#4E665C;margin-bottom:0;}
    .rc-steps{display:flex;gap:8px;flex-wrap:wrap;margin-top:22px;}
    .rc-steps.rc-steps--bar{margin:18px 0 22px;}
    .rc-stepitem{display:flex;align-items:center;gap:8px;padding:7px 14px 7px 7px;border-radius:999px;background:rgba(255,255,255,.7);border:1px solid var(--rc-line);font-size:.85rem;font-weight:600;color:var(--rc-muted);}
    .rc-stepitem b{width:24px;height:24px;border-radius:50%;display:grid;place-items:center;background:var(--rc-soft);color:var(--rc-green);font-size:.78rem;}
    .rc-stepitem.is-active{background:var(--rc-green);border-color:var(--rc-green);color:white;}
    .rc-stepitem.is-active b{background:white;color:var(--rc-green);}
    .rc-stepitem.is-done b{background:var(--rc-green);color:white;}

    /* Pills */
    .rc-pills{margin:2px 0 4px;}
    .rc-pill{display:inline-flex;align-items:center;gap:5px;padding:5px 12px;background:var(--rc-soft);color:#126247;border-radius:999px;font-size:.8rem;font-weight:700;margin:0 6px 8px 0;border:1px solid transparent;}
    .rc-pill--urgent{background:#FDE7E7;color:#A61B1B;border-color:#F6C4C4;}
    .rc-pill--high{background:#FFEEDD;color:#A3480B;border-color:#F8D3B0;}
    .rc-pill--medium{background:#FFF6D8;color:#7A5B12;border-color:#F1E0A6;}
    .rc-pill--low{background:#E3F4E9;color:#1D6B41;border-color:#C5E6D1;}
    .rc-pill--sent{background:#E8EEF9;color:#2C4A86;}
    .rc-pill--progress{background:#FFF2DC;color:#8A5A0B;}
    .rc-pill--done{background:#E3F4E9;color:#1D6B41;}
    .rc-pill--muted{background:white;color:var(--rc-muted);border-color:var(--rc-line);font-weight:600;}

    /* Section labels and evidence chips */
    .rc-label{font-size:.78rem;font-weight:700;letter-spacing:1.2px;text-transform:uppercase;color:var(--rc-muted);margin:14px 0 6px;}
    .rc-chip{display:inline-block;padding:4px 10px;border-radius:8px;font-size:.82rem;font-weight:600;margin:0 6px 6px 0;}
    .rc-chip--ok{background:#E3F4E9;color:#1D6B41;}
    .rc-chip--miss{background:#F1F3F2;color:#6B7A74;border:1px dashed #C9D3CE;}
    .rc-tip{display:flex;gap:12px;align-items:flex-start;padding:12px 0;border-bottom:1px solid #EDF2EE;}
    .rc-tip:last-child{border-bottom:none;}
    .rc-tip .rc-tipicon{width:34px;height:34px;flex:0 0 34px;border-radius:10px;background:var(--rc-soft);display:grid;place-items:center;font-size:1rem;}
    .rc-tip b{display:block;color:#143B32;font-size:.95rem;margin-bottom:2px;}
    .rc-tip span{color:var(--rc-muted);font-size:.9rem;line-height:1.55;}
    .rc-footer{color:#718079;font-size:.78rem;margin-top:44px;border-top:1px solid var(--rc-line);padding-top:18px;line-height:1.7;}

    /* Cards, forms and inputs */
    div[data-testid="stForm"],div[data-testid="stVerticalBlockBorderWrapper"]{border-radius:18px;}
    div[data-testid="stForm"]{background:white;padding:26px;border:1px solid var(--rc-line);box-shadow:0 1px 2px rgba(20,59,50,.04),0 8px 24px rgba(20,59,50,.05);}
    div[data-testid="stLayoutWrapper"]>div[data-testid="stVerticalBlock"]{background:white;border-color:var(--rc-line)!important;border-radius:18px;box-shadow:0 1px 2px rgba(20,59,50,.04),0 8px 24px rgba(20,59,50,.05);}
    div[data-testid="stTextInputRootElement"],div[data-testid="stTextAreaRootElement"],div[data-baseweb="select"]>div{background:#FBFCFB!important;border:1px solid #D3DED7!important;border-radius:11px!important;}
    div[data-testid="stTextInputRootElement"]:focus-within,div[data-testid="stTextAreaRootElement"]:focus-within{border-color:var(--rc-green)!important;box-shadow:0 0 0 3px rgba(19,106,81,.15);}
    div[data-testid="stTextInputRootElement"] input,div[data-testid="stTextAreaRootElement"] textarea{background:transparent!important;font-size:1rem;}
    [data-testid="stFileUploaderDropzone"]{background:#FBFCFB!important;border:1.5px dashed #C3D3C9!important;border-radius:12px!important;}
    div[data-baseweb="select"]>div{background:#FBFCFB!important;}
    div[data-testid="stMetric"]{background:white;border:1px solid var(--rc-line);border-radius:16px;padding:18px 20px;box-shadow:0 1px 2px rgba(20,59,50,.04);}
    [data-testid="stMetricValue"],[data-testid="stMetricValue"] div,[data-testid="stMetricValue"] p{font-size:2.1rem!important;font-weight:800!important;color:#143B32;line-height:1.2;}
    [data-testid="stMetricLabel"] p{font-size:.88rem!important;font-weight:600;color:var(--rc-muted);}
    .stButton button,.stDownloadButton button,div[data-testid="stFormSubmitButton"] button{border-radius:11px;min-height:46px;font-weight:600;font-size:.98rem;}
    button[kind="primary"],button[kind="primaryFormSubmit"]{background:var(--rc-green)!important;border-color:var(--rc-green)!important;color:white!important;}
    button[kind="primary"]:hover,button[kind="primaryFormSubmit"]:hover{background:var(--rc-green-dark)!important;border-color:var(--rc-green-dark)!important;}
    div[data-testid="stAlert"]{border-radius:14px;}
    div[data-testid="stCode"] pre{font-size:1.05rem!important;border-radius:12px;}
    div[data-testid="stTabs"] button[role="tab"] p{font-weight:600;font-size:.98rem;}
    div[data-testid="stProgress"]>div>div>div>div{background:var(--rc-green);}

    @media(max-width:640px){
      .block-container{padding:3.6rem 1rem 2rem;}
      h1{font-size:1.9rem!important;}
      .rc-hero{padding:24px 20px;border-radius:18px;margin-top:12px;}
      .rc-hero p{font-size:.98rem;}
      .rc-stepitem{font-size:.78rem;padding:5px 11px 5px 5px;}
      .rc-stepitem b{width:20px;height:20px;}
      div[data-testid="stForm"]{padding:16px;}
      div[data-testid="stElementContainer"]:has(div[data-testid="stRadio"]),div[data-testid="stRadio"],div[data-testid="stRadio"]>div{width:100%!important;}
      div[data-testid="stHorizontalBlock"]:has(div[data-testid="stMetric"]){flex-wrap:wrap!important;gap:10px!important;}
      div[data-testid="stHorizontalBlock"]:has(div[data-testid="stMetric"])>div[data-testid="stColumn"]{min-width:calc(50% - 5px)!important;flex:1 1 calc(50% - 5px)!important;width:calc(50% - 5px)!important;}
      div[data-testid="stMetric"]{padding:12px 14px;}
      [data-testid="stMetricValue"],[data-testid="stMetricValue"] div,[data-testid="stMetricValue"] p{font-size:1.6rem!important;}
      div[data-testid="stRadioGroup"]{display:flex!important;width:100%;}
      .rc-steps{flex-wrap:nowrap;}
      .rc-stepitem:not(.is-active) span{display:none;}
      .rc-stepitem:not(.is-active){padding:5px;}
      div[data-testid="stRadioGroup"]>div{flex:1;}
      label[data-testid="stRadioOption"]{width:100%;justify-content:center;padding:9px 4px;}
      label[data-testid="stRadioOption"]>div{width:100%;justify-content:center;}
      label[data-testid="stRadioOption"] p{font-size:.86rem;text-align:center;}
    }
    </style>""", unsafe_allow_html=True)


def pills(*values):
    def label(value):
        value = str(value)
        icon = CATEGORY_ICONS.get(value)
        return f"{icon} {value}" if icon else value
    st.markdown(
        '<div class="rc-pills">' + "".join(
            f'<span class="{PILL_CLASSES.get(str(v), "rc-pill")}">{html.escape(label(v))}</span>' for v in values
        ) + "</div>",
        unsafe_allow_html=True,
    )


def section_label(text):
    st.markdown(f'<div class="rc-label">{html.escape(text)}</div>', unsafe_allow_html=True)


def stepper(active, *, bar=True):
    steps = ("Kể lại sự cố", "Kiểm tra tóm tắt", "Theo dõi phiếu")
    items = []
    for number, name in enumerate(steps, start=1):
        state = "is-active" if number == active else ("is-done" if number < active else "")
        mark = "✓" if number < active else str(number)
        items.append(f'<div class="rc-stepitem {state}" title="{name}"><b>{mark}</b><span>{name}</span></div>')
    return f'<div class="rc-steps{" rc-steps--bar" if bar else ""}">' + "".join(items) + "</div>"


def analysis_card(analysis):
    if analysis.get("emergency"):
        st.error("🚨 **Có dấu hiệu nguy hiểm.** Rời xa khu vực, liên hệ chủ trọ và hỗ trợ khẩn cấp tại địa phương ngay; không chờ xử lý phiếu.")
    pills(analysis["category"], analysis["priority"], "Gemini AI" if analysis["source"] == "gemini" else "Phân tích demo")
    section_label("Tóm tắt")
    st.text(analysis["summary"])
    if analysis.get("notice"):
        st.caption(analysis["notice"])
    if analysis.get("safe_advice"):
        section_label("Bạn nên làm gì lúc này")
        for advice in analysis["safe_advice"]:
            st.markdown("👉 " + advice)
    if analysis.get("follow_up_questions"):
        st.markdown("**Thông tin nên bổ sung cho chủ trọ**")
        for question in analysis["follow_up_questions"]:
            st.text("• " + question)


def receipt_card(receipt):
    st.success("🎉 Đã gửi phiếu. Chủ trọ có thể xem yêu cầu trong dashboard.")
    with st.container(border=True):
        st.subheader("Giữ lại thông tin tra cứu của bạn")
        st.caption("Bạn cần cả mã phiếu và khóa tra cứu để xem tình trạng sau này. Hãy lưu lại ngay, không chia sẻ khóa với người khác.")
        st.markdown("**Mã phiếu**")
        st.code(receipt["ticket_code"], language=None)
        token = receipt.get("tracking_token")
        if token:
            st.markdown("**Khóa tra cứu**")
            st.code(token, language=None)
            body = f"ROOMCARE AI\nMã phiếu: {receipt['ticket_code']}\nKhóa tra cứu: {token}\nPhòng: {receipt['room']}\nHãy giữ riêng thông tin này.\n"
            st.download_button("Lưu thông tin tra cứu", body, file_name=f"{receipt['ticket_code']}.txt", mime="text/plain", key="download_receipt", type="primary", use_container_width=True)
        else:
            st.info("Phiếu đã được ghi nhận trước đó. Hãy dùng khóa tra cứu đã lưu từ lần gửi đầu tiên.")
    if st.button("Báo một sự cố khác", key="new_issue"):
        st.session_state.pop("receipt", None)
        st.session_state.pop("pending_issue", None)
        st.session_state.pop("issue_draft", None)
        st.session_state["form_number"] = st.session_state.get("form_number", 0) + 1
        st.rerun()


def run_aeat_analysis(description, image_bytes, image_mime, settings, consent, *, answer_texts=()):
    # Screen immediately before any remote API request.
    if detect_emergency(description) or any(detect_emergency(text) for text in answer_texts):
        result = analyze_issue(description, image_bytes, image_mime, "", settings.gemini_model)
        result["emergency"] = True
        result["notice"] = "Sàng lọc an toàn bằng quy tắc: không chờ Gemini khi có dấu hiệu nguy hiểm."
        return enforce_safety(result, description)
    return analyze_issue(
        description, image_bytes, image_mime, settings.gemini_api_key, settings.gemini_model,
        use_gemini=consent,
    )


def analyze_supplements(pending, answers, settings):
    description = compose_description(pending["description"], answers, include_labels=False)
    answer_texts = (answer["answer"] for answer in answers)
    return run_aeat_analysis(
        description, pending["image_bytes"], pending["image_mime"], settings, pending.get("consent", False),
        answer_texts=answer_texts,
    )


def aeat_panel(review):
    st.markdown("**Kiểm tra thông tin (AEAT)**")
    count, total = review["covered_fields"], review["required_fields"]
    st.progress(count / total, text=f"{count}/{total} nhóm thông tin có dấu hiệu hoặc câu trả lời")
    chips = [f'<span class="rc-chip rc-chip--ok">✓ {html.escape(item["label"])}</span>' for item in review["evidence"].values()]
    chips += [f'<span class="rc-chip rc-chip--miss">? {html.escape(label)}</span>' for label in review["missing_fields"]]
    if chips:
        st.markdown("".join(chips), unsafe_allow_html=True)
    st.caption("Độ phủ dựa trên dấu hiệu văn bản và câu trả lời, không phải xác suất đúng. Ảnh chưa được tính là bằng chứng đã xác minh.")
    if review["requires_human_review"]:
        st.info("Chủ trọ cần xác minh thông tin hoặc nguy cơ. Bạn vẫn có thể gửi phiếu ngay.")


def student_page(settings, store):
    if st.session_state.get("receipt"):
        st.markdown(stepper(3), unsafe_allow_html=True)
        receipt_card(st.session_state["receipt"])
        return
    pending = st.session_state.get("pending_issue")
    if not pending:
        st.markdown('''<div class="rc-hero"><div class="rc-eyebrow">GÓC NHỎ AN TÂM · SINH VIÊN</div>
        <h1>Phòng có sự cố?<br>Để RoomCare giúp bạn.</h1>
        <p>Kể lại điều đang xảy ra hoặc gửi một tấm ảnh. RoomCare giúp làm rõ thông tin để chủ trọ tiếp nhận và theo dõi sửa chữa.</p>'''
                    + stepper(1, bar=False) + "</div>", unsafe_allow_html=True)
    if pending:
        st.markdown(stepper(2), unsafe_allow_html=True)
        st.subheader("Kiểm tra trước khi gửi")
        answers = pending.get("answers", [])
        combined_description = compose_description(pending["description"], answers)
        evidence_description = compose_description(pending["description"], answers, include_labels=False)
        final_analysis = enforce_safety(pending["analysis"], evidence_description)
        review = assess(pending["description"], final_analysis, answers)
        final_analysis["aeat"] = review
        final_analysis["follow_up_questions"] = []
        with st.container(border=True):
            st.caption(f"Phòng {pending['room']} · Thông tin gợi ý cần được chủ trọ xác minh")
            analysis_card(final_analysis)
            aeat_panel(review)
            if pending["image_bytes"]:
                st.image(pending["image_bytes"], caption="Ảnh đính kèm", width=320)
            with st.expander("Xem thông tin đã cung cấp"):
                st.text(combined_description or "Chỉ gửi hình ảnh.")
        question = review["next_question"]
        answer = ""
        if question and not final_analysis["emergency"]:
            question_box = st.container(border=True)
            question_box.markdown(f"**💬 Câu hỏi bổ sung {len(answers) + 1}/{MAX_QUESTIONS}**")
            question_box.markdown(question["question"])
            answer = question_box.text_area("Câu trả lời của bạn", max_chars=MAX_ANSWER, key=f"aeat_answer_{pending['request_id']}_{len(answers)}").strip()
            answer_is_emergency = detect_emergency(answer)
            if answer_is_emergency:
                question_box.error("Có dấu hiệu nguy hiểm. Rời xa khu vực và liên hệ hỗ trợ khẩn cấp ngay; không chờ trả lời thêm.")
            qa, skip = question_box.columns(2)
            submitted_answer = qa.button("Xác nhận & phân tích lại", disabled=not answer, use_container_width=True)
            skipped = skip.button("Không biết / bỏ qua câu này", use_container_width=True)
            if submitted_answer or skipped:
                accepted_answer = answer if submitted_answer or answer_is_emergency else ""
                next_answers = [*answers, {**question, "answer": accepted_answer}]
                if accepted_answer:
                    with st.spinner("Đang kiểm tra thông tin bổ sung…"):
                        pending["analysis"] = analyze_supplements(pending, next_answers, settings)
                pending["answers"] = next_answers
                st.session_state["pending_issue"] = pending
                st.rerun()
        elif review["requires_human_review"] and not final_analysis["emergency"]:
            st.caption("Đã đạt giới hạn câu hỏi hoặc chưa đủ thông tin. Phiếu được đánh dấu cần xác minh.")
        left, right = st.columns(2)
        if left.button("Gửi phiếu cho chủ trọ", type="primary", use_container_width=True):
            if question and answer:
                next_answers = [*answers, {**question, "answer": answer}]
                combined_description = compose_description(pending["description"], next_answers)
                with st.spinner("Đang kiểm tra thông tin cuối cùng…"):
                    final_analysis = analyze_supplements(pending, next_answers, settings)
                final_analysis["aeat"] = assess(pending["description"], final_analysis, next_answers)
                final_analysis["follow_up_questions"] = []
                pending["analysis"] = final_analysis
                pending["answers"] = next_answers
                st.session_state["pending_issue"] = pending
            try:
                receipt = store.create_ticket(pending["room"], combined_description, final_analysis, pending["image_bytes"], pending["image_mime"], pending["request_id"], tracking_token=pending["tracking_token"])
            except Exception:
                st.error("Chưa lưu được phiếu. Hãy thử lại; nội dung bạn nhập vẫn được giữ ở đây.")
            else:
                st.session_state["receipt"] = receipt
                st.session_state.pop("pending_issue", None)
                st.rerun()
        if right.button("Sửa mô tả", use_container_width=True):
            st.session_state["issue_draft"] = {**pending, "description": evidence_description[:3000]}
            st.session_state["form_number"] = st.session_state.get("form_number", 0) + 1
            st.session_state.pop("pending_issue", None)
            st.rerun()
        return

    main, aside = st.columns([1.65, 1], gap="large")
    with main:
        st.subheader("Báo sự cố")
        n = st.session_state.get("form_number", 0)
        draft = st.session_state.get("issue_draft", {})
        with st.form(f"issue_form_{n}"):
            room = st.text_input("Số phòng", value=draft.get("room", ""), max_chars=30, placeholder="Ví dụ: A203", key=f"room_{n}")
            description = st.text_area("Phòng bạn đang gặp vấn đề gì?", value=draft.get("description", ""), height=140, max_chars=3000, placeholder="Ví dụ: Điều hòa bật lên nhưng không mát, đèn trên máy nhấp nháy từ tối qua.", key=f"description_{n}")
            photo = st.file_uploader("Ảnh sự cố (không bắt buộc)", type=["jpg", "jpeg", "png", "webp"], help="Tối đa 5 MB. Chụp từ vị trí an toàn, tránh giấy tờ và thông tin cá nhân.", key=f"photo_{n}")
            remove_photo = False
            if draft.get("image_bytes"):
                st.caption("Ảnh đã chọn vẫn được giữ. Tải ảnh mới để thay thế.")
                remove_photo = st.checkbox("Bỏ ảnh đã chọn")
            if settings.gemini_api_key:
                st.caption("Nếu bạn đồng ý, mô tả và ảnh sẽ được gửi tới Google Gemini để phân tích. Nếu không, ứng dụng dùng phân loại demo.")
                consent = st.checkbox("Tôi đồng ý gửi mô tả và ảnh tới Gemini", key=f"consent_{n}")
            else:
                consent = False
                st.caption("Chưa bật Gemini: ứng dụng dùng quy tắc demo và không phân tích nội dung ảnh.")
            submitted = st.form_submit_button("Phân tích sự cố →", type="primary", use_container_width=True)
        if submitted:
            if not room.strip():
                st.error("Bạn cần nhập số phòng.")
            elif not description.strip() and not photo and (not draft.get("image_bytes") or remove_photo):
                st.error("Hãy mô tả sự cố hoặc thêm một ảnh.")
            elif time.time() - st.session_state.get("last_analysis_at", 0) < 5:
                st.warning("Vui lòng đợi vài giây trước khi phân tích lại.")
            else:
                image_bytes = draft.get("image_bytes") if not remove_photo else None
                image_mime = draft.get("image_mime") if image_bytes else None
                try:
                    if photo:
                        image_bytes, image_mime = validate_image(photo.getvalue())
                except ValueError as error:
                    st.error(str(error))
                    return
                st.session_state["last_analysis_at"] = time.time()
                with st.spinner("Đang đọc thông tin sự cố…"):
                    analysis = run_aeat_analysis(description.strip(), image_bytes, image_mime, settings, consent)
                st.session_state["pending_issue"] = dict(room=room.strip(), description=description.strip(), image_bytes=image_bytes, image_mime=image_mime, analysis=analysis, answers=[], consent=consent, request_id=str(uuid.uuid4()), tracking_token=secrets.token_urlsafe(32))
                st.rerun()
    with aside:
        st.subheader("Mô tả rõ, bớt chờ lâu")
        with st.container(border=True):
            st.markdown(
                '<div class="rc-tip"><div class="rc-tipicon">🔌</div><div><b>Thiết bị nào gặp lỗi?</b><span>Điều hòa, vòi nước, ổ điện, Wi-Fi…</span></div></div>'
                '<div class="rc-tip"><div class="rc-tipicon">👀</div><div><b>Bạn thấy hiện tượng gì?</b><span>Kể hiện tượng và lúc bắt đầu. Bạn không cần tự tìm nguyên nhân.</span></div></div>'
                '<div class="rc-tip"><div class="rc-tipicon">📷</div><div><b>Ảnh giúp chủ trọ hiểu nhanh</b><span>Chụp toàn cảnh và vị trí sự cố từ nơi an toàn.</span></div></div>',
                unsafe_allow_html=True,
            )
        st.warning("🔥 **Có khói, tia lửa, mùi gas hoặc rò điện?** Rời xa khu vực và gọi hỗ trợ ngay. Đừng chờ phản hồi từ ứng dụng.")


def ticket_detail(ticket):
    pills(ticket["status"], ticket["category"], ticket["priority"])
    st.subheader(ticket["ticket_code"])
    st.caption(f"Phòng {ticket['room']} · Gửi lúc {display_time(ticket['created_at'])}")
    st.text(ticket["ai_summary"])
    review = (ticket.get("analysis") or {}).get("aeat")
    if isinstance(review, dict) and review.get("version") in ("aeat-v1", REVIEW_VERSION):
        with st.expander("Thông tin bổ sung & độ phủ AEAT"):
            aeat_panel(review)
    with st.expander("Mô tả và ảnh đã gửi"):
        st.text(ticket["description"] or "Chỉ gửi hình ảnh.")
        if ticket.get("image_bytes"):
            st.image(ticket["image_bytes"], width=360)
    section_label("Tiến trình xử lý")
    for event in ticket.get("history", []):
        st.markdown(f"**{html.escape(event['status'])}** · <span style='color:#5F736C'>{display_time(event['created_at'])}</span>", unsafe_allow_html=True)
        if event.get("note"):
            st.text(event["note"])


def tracking_page(store):
    st.title("Phiếu của bạn đến đâu rồi?")
    st.write("Nhập mã phiếu và khóa tra cứu bạn nhận được khi gửi phiếu để xem cập nhật từ chủ trọ.")
    with st.form("tracking_form"):
        code = st.text_input("Mã phiếu", placeholder="RC-…", max_chars=60)
        token = st.text_input("Khóa tra cứu", type="password", max_chars=150)
        submitted = st.form_submit_button("Tra cứu tình trạng", type="primary", use_container_width=True)
    if submitted:
        if not code.strip() or not token.strip():
            st.warning("Hãy nhập cả mã phiếu và khóa tra cứu.")
            return
        try:
            ticket = store.lookup_ticket(code.strip().upper(), token.strip())
        except Exception:
            st.error("Chưa thể tra cứu lúc này. Vui lòng thử lại sau.")
            return
        if ticket:
            with st.container(border=True):
                ticket_detail(ticket)
        else:
            st.error("Không tìm thấy phiếu với thông tin này. Hãy kiểm tra lại mã phiếu và khóa tra cứu.")


def admin_login(settings, store):
    st.title("Không gian chủ trọ")
    st.write("Theo dõi những việc cần làm để mỗi căn phòng đều được chăm sóc.")
    if settings.demo_mode and not settings.admin_password_hash:
        st.info("Tài khoản demo: chu-tro / RoomCareDemo2026! · Chỉ dùng dữ liệu giả lập.")
    with st.form("login_form"):
        username = st.text_input("Tên đăng nhập", max_chars=80)
        password = st.text_input("Mật khẩu", type="password", max_chars=256)
        login = st.form_submit_button("Đăng nhập", type="primary", use_container_width=True)
    if login:
        # A single configured-account bucket prevents guessing alternate usernames
        # from bypassing the persistent login limit.
        bucket = settings.admin_username
        if not store.check_login_allowed(bucket):
            st.error("Có nhiều lần đăng nhập không thành công. Vui lòng thử lại sau 15 phút.")
            return
        success = authenticate(username, password, settings)
        store.record_login_attempt(bucket, success)
        if success:
            st.session_state["admin_until"] = time.time() + 3600
            st.rerun()
        else:
            st.error("Tên đăng nhập hoặc mật khẩu không đúng.")


def dashboard(settings, store):
    if st.session_state.get("admin_until", 0) < time.time():
        st.session_state.pop("management_report", None)
        admin_login(settings, store)
        return
    title, exit_column = st.columns([5, 1])
    title.title("Chăm sóc từng căn phòng")
    if exit_column.button("Đăng xuất", use_container_width=True):
        st.session_state.pop("admin_until", None)
        st.session_state.pop("management_report", None)
        st.rerun()
    st.caption(f"{settings.building_name} · Phiên quản lý kéo dài 60 phút")
    if settings.demo_mode:
        with st.expander("Dữ liệu mẫu cho buổi demo"):
            st.write("Thêm bộ sự cố giả lập. Bấm lại không tạo bản sao.")
            if st.button("Nạp dữ liệu demo"):
                count = store.seed_demo()
                st.success(f"Đã thêm {count} phiếu mẫu.")
    tickets = store.list_tickets()
    fingerprint = tuple((t["ticket_code"], t["updated_at"]) for t in tickets)
    if st.session_state.get("report_fingerprint") != fingerprint:
        st.session_state.pop("management_report", None)
    metrics = st.columns(4)
    metrics[0].metric("Tổng số phiếu", len(tickets))
    metrics[1].metric("Cần tiếp nhận", sum(t["status"] == "Đã gửi" for t in tickets))
    metrics[2].metric("Đang xử lý", sum(t["status"] == "Đang xử lý" for t in tickets))
    metrics[3].metric("Cần ưu tiên", sum(t["priority"] in {"Cao", "Khẩn cấp"} and t["status"] != "Hoàn thành" for t in tickets))
    manage, report_tab = st.tabs(["Danh sách & xử lý", "Tổng quan & báo cáo AI"])
    with manage:
        st.subheader("Hôm nay cần xử lý gì?")
        filters = st.columns(4)
        status_filter = filters[0].selectbox("Trạng thái", ["Tất cả", *STATUSES])
        category_filter = filters[1].selectbox("Nhóm sự cố", ["Tất cả", *CATEGORIES])
        room_filter = filters[2].selectbox("Phòng", ["Tất cả", *sorted({t['room'] for t in tickets})])
        priority_filter = filters[3].selectbox("Ưu tiên", ["Tất cả", *PRIORITIES])
        selected = [t for t in tickets if (status_filter == "Tất cả" or t["status"] == status_filter) and (category_filter == "Tất cả" or t["category"] == category_filter) and (room_filter == "Tất cả" or t["room"] == room_filter) and (priority_filter == "Tất cả" or t["priority"] == priority_filter)]
        selected.sort(key=lambda t: (t["status"] == "Hoàn thành", -PRIORITIES.index(t["priority"]), t["created_at"]))
        if not selected:
            st.info("Chưa có phiếu phù hợp. Phiếu mới từ sinh viên sẽ xuất hiện tại đây.")
        else:
            rows = [{"Mã phiếu": t["ticket_code"], "Phòng": t["room"], "Nhóm": f'{CATEGORY_ICONS.get(t["category"], "")} {t["category"]}', "Ưu tiên": f'{PRIORITY_DOTS.get(t["priority"], "")} {t["priority"]}', "Trạng thái": t["status"], "Tóm tắt": t["ai_summary"]} for t in selected]
            st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
            chosen_code = st.selectbox("Chọn phiếu để xử lý", [t["ticket_code"] for t in selected], format_func=lambda c: next(f"{c} · Phòng {t['room']} · {t['category']}" for t in selected if t["ticket_code"] == c))
            chosen = next(t for t in selected if t["ticket_code"] == chosen_code)
            with st.container(border=True):
                ticket_detail(chosen)
            with st.form(f"update_{chosen_code}_{chosen['updated_at']}"):
                st.markdown("**Cập nhật phiếu**")
                new_status = st.selectbox("Trạng thái mới", STATUSES, index=STATUSES.index(chosen["status"]))
                cols = st.columns(2)
                category = cols[0].selectbox("Xác nhận nhóm sự cố", CATEGORIES, index=CATEGORIES.index(chosen["category"]))
                priority = cols[1].selectbox("Xác nhận mức ưu tiên", PRIORITIES, index=PRIORITIES.index(chosen["priority"]))
                note = st.text_area("Ghi chú cho sinh viên", value=chosen.get("admin_note", ""), max_chars=2000, placeholder="Ví dụ: Thợ sẽ đến kiểm tra lúc 14:00 ngày mai.")
                st.caption("Ghi chú này hiển thị cho người giữ khóa tra cứu. Không ghi thông tin nội bộ hoặc mật khẩu.")
                updated = st.form_submit_button("Lưu cập nhật", type="primary")
            if updated:
                store.update_ticket(chosen_code, new_status, note, category=category, priority=priority)
                st.session_state.pop("management_report", None)
                st.session_state["update_success"] = True
                st.rerun()
        if st.session_state.pop("update_success", False):
            st.success("Đã lưu cập nhật. Sinh viên có thể tra cứu tình trạng mới.")
        if st.button("Làm mới danh sách"):
            st.rerun()
    with report_tab:
        st.subheader("Nhìn rõ các sự cố thường gặp")
        if tickets:
            chart_a, chart_b = st.columns(2)
            chart_a.markdown("**Theo nhóm sự cố**")
            chart_a.bar_chart(pd.Series(Counter(t["category"] for t in tickets), name="Số phiếu"), color="#238261")
            chart_b.markdown("**Theo trạng thái**")
            chart_b.bar_chart(pd.Series(Counter(t["status"] for t in tickets), name="Số phiếu"), color="#86AB8D")
            st.caption("Báo cáo tính trên toàn bộ phiếu. Gemini chỉ nhận số liệu tổng hợp; không nhận ảnh, mô tả gốc hoặc khóa tra cứu.")
            if st.button("Tạo báo cáo quản lý", type="primary"):
                with st.spinner("Đang tổng hợp các việc cần ưu tiên…"):
                    st.session_state["management_report"] = generate_report(tickets, settings.gemini_api_key, settings.gemini_model)
                    st.session_state["report_fingerprint"] = fingerprint
            report = st.session_state.get("management_report")
            if report:
                pills("Gemini AI" if report["source"] == "gemini" else "Báo cáo demo")
                st.text(report["text"])
                st.caption(report.get("notice", ""))
                st.download_button("Tải báo cáo", report["text"], file_name="roomcare-bao-cao.txt", mime="text/plain")
        else:
            st.info("Báo cáo sẽ xuất hiện khi có phiếu. Bạn có thể nạp dữ liệu mẫu để thử.")


def main():
    styling()
    brand_slot = st.empty()
    brand_html = '<div class="rc-top"><div class="rc-brand"><div class="rc-logo">⌂</div><div>RoomCare AI<small>CHĂM CHÚT NƠI BẠN Ở</small></div></div>{badge}</div>'
    brand_slot.markdown(brand_html.format(badge=""), unsafe_allow_html=True)
    try:
        settings = load_settings()
        store = get_store(settings.database_url)
        store.init_db()
    except ValueError as error:
        st.error(str(error))
        st.info("Chủ ứng dụng xem hướng dẫn cấu hình trong README và docs/DEPLOYMENT.md.")
        st.stop()
    except Exception:
        st.error("Chưa kết nối được cơ sở dữ liệu. Chủ ứng dụng cần kiểm tra cấu hình và quyền kết nối.")
        st.stop()
    badge = ""
    if settings.demo_mode:
        badge_title = "Chỉ sử dụng dữ liệu giả lập." + (" Dữ liệu đang lưu trên máy chạy ứng dụng." if not settings.shared_database else " Dữ liệu dùng chung giữa các thiết bị.")
        badge = f'<span class="rc-badge" title="{html.escape(badge_title)}">Bản demo · dữ liệu giả lập</span>'
    brand_slot.markdown(brand_html.format(badge=badge), unsafe_allow_html=True)
    nav = st.radio("Điều hướng", ["Báo sự cố", "Tra cứu phiếu", "Chủ trọ"], horizontal=True, label_visibility="collapsed", key="navigation")
    try:
        if nav == "Báo sự cố":
            student_page(settings, store)
        elif nav == "Tra cứu phiếu":
            tracking_page(store)
        else:
            dashboard(settings, store)
    except Exception:
        st.error("Thao tác chưa hoàn tất. Vui lòng thử lại; ứng dụng không hiển thị chi tiết kết nối để bảo vệ dữ liệu.")
    st.markdown('<div class="rc-footer">RoomCare AI · Một nơi ở tốt hơn, bắt đầu từ một phản hồi. · AEAT v1.1<br>AI hỗ trợ tiếp nhận; chủ trọ và người có chuyên môn xác minh sự cố.</div>', unsafe_allow_html=True)


if __name__ == "__main__":
    main()
