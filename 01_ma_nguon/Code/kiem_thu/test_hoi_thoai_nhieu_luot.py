"""
Bộ test tái hiện và kiểm thử hồi quy cho hội thoại nhiều lượt (Ca A, B, C, D, E):
- Ghép câu trả lời ngắn ở lượt sau vào đúng trường hợp đang trao đổi.
- Đính chính ("lúc nãy nói nhầm, tôi không chóng mặt").
- Câu trả lời mơ hồ ("không") khi có nhiều câu hỏi đang chờ -> hỏi lại ngắn gọn, không đoán.
- Bắt đầu trường hợp mới -> xóa trạng thái hội thoại cũ, không mang triệu chứng cũ sang.
- Đổi bộ dữ liệu/mô hình -> không dùng kết quả lỗi thời của model cũ.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "01_ma_nguon" / "Code"))

from ung_dung.bo_nap_tai_nguyen import load_model_bundle
from ung_dung.bo_tra_loi_chatbot import (
    build_clarifying_questions,
    create_empty_dialogue_state,
    extract_canonical_symptom_ids,
    process_conversation_turn,
)


@pytest.fixture(scope="module")
def lr_s2d():
    b = load_model_bundle("symptom2disease", "logistic_regression")
    assert b is not None
    return b


def test_case_a_and_b_multiturn_followup_and_duration(lr_s2d) -> None:
    state = create_empty_dialogue_state()

    # Lượt 1 (Ca A)
    state, r1 = process_conversation_turn(
        state,
        "Tôi bị ho và không sốt nhưng mắc ói và chóng mặt.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    assert r1["status"] == "ok"
    q1 = build_clarifying_questions(r1)
    assert len(q1) == 3
    assert any("ho" in q.lower() for q in q1)
    assert any("nôn" in q.lower() for q in q1)
    assert any("chóng mặt" in q.lower() for q in q1)
    assert not any("sốt" in q.lower() or "đau bụng" in q.lower() for q in q1)

    # Lượt 2 (Ca A tiếp): cập nhật chi tiết, giữ không sốt, không hỏi lại các ý đã rõ
    state, r2 = process_conversation_turn(
        state,
        "Ho khan, chỉ mắc ói chứ chưa ói, đứng dậy thì xây xẩm.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    assert r2["status"] == "ok"
    ids2 = " | ".join(extract_canonical_symptom_ids(r2["query_text"]))
    assert "cough" in ids2 and "nausea" in ids2 and "dizziness" in ids2
    assert "fever" not in ids2 and "vomiting" not in ids2
    q2 = build_clarifying_questions(r2)
    assert not any("ho khan hay" in q.lower() for q in q2)
    assert not any("đã nôn" in q.lower() for q in q2)
    assert not any("quay cuồng" in q.lower() for q in q2)
    assert not any("sốt" in q.lower() for q in q2)

    # Lượt 3 (Ca B): bổ sung thời gian "Bị ba ngày rồi." -> gắn vào ca hiện tại, không bị từ chối
    state, r3 = process_conversation_turn(
        state,
        "Bị ba ngày rồi.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    assert r3["status"] == "ok"
    q3 = build_clarifying_questions(r3)
    assert not any("bắt đầu từ khi nào" in q.lower() for q in q3)


def test_case_c_correction_removes_dizziness_keeps_others(lr_s2d) -> None:
    state = create_empty_dialogue_state()
    state, _ = process_conversation_turn(
        state,
        "Tôi bị ho và không sốt nhưng mắc ói và chóng mặt.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    state, _ = process_conversation_turn(
        state,
        "Ho khan, chỉ mắc ói chứ chưa ói, đứng dậy thì xây xẩm.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    state, r_corr = process_conversation_turn(
        state,
        "Lúc nãy nói nhầm, tôi không chóng mặt.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    assert r_corr["status"] == "ok"
    ids = " | ".join(extract_canonical_symptom_ids(r_corr["query_text"]))
    assert "cough" in ids and "dry cough" in ids and "nausea" in ids
    assert "dizziness" not in ids and "fever" not in ids


def test_case_d_ambiguous_reply_when_multiple_pending_questions(lr_s2d) -> None:
    state = create_empty_dialogue_state()
    state, r1 = process_conversation_turn(
        state,
        "Tôi bị ho và chóng mặt.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    assert len(state["pending_questions"]) >= 2
    state, r_amb = process_conversation_turn(
        state,
        "không",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    assert r_amb["status"] == "rejected"
    assert r_amb["reason"] == "ambiguous_reply"
    # Không phủ định toàn bộ triệu chứng đã khai báo trước đó
    assert any("ho" in c or "chóng mặt" in c for c in state["current_clauses"])


def test_case_e_new_case_resets_old_symptoms_and_model_switch_recomputes(lr_s2d) -> None:
    state = create_empty_dialogue_state()
    state, _ = process_conversation_turn(
        state,
        "Tôi bị ho và chóng mặt.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    # Bắt đầu ca mới
    state, r_reset = process_conversation_turn(
        state,
        "Bắt đầu trường hợp mới",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    assert r_reset["reason"] == "conversation_reset"
    assert state["active"] is False
    assert state["current_clauses"] == []

    # Lượt sau ở ca mới không mang triệu chứng cũ (ho, chóng mặt) sang
    b_tab = load_model_bundle("disease_symptom_extensive", "logistic_regression")
    state, r_new = process_conversation_turn(
        state,
        "Tôi bị tiêu chảy và buồn nôn.",
        b_tab,
        "disease_symptom_extensive",
        "logistic_regression",
    )
    assert r_new["status"] == "ok"
    ids_new = " | ".join(extract_canonical_symptom_ids(r_new["query_text"]))
    assert "diarrhea" in ids_new and "nausea" in ids_new
    assert "cough" not in ids_new and "dizziness" not in ids_new
    assert r_new["matched_tabular_features"]  # chạy đúng bundle tabular, không dùng kết quả cũ
