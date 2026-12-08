"""
Bộ test tái hiện 4 lỗi hội thoại nhiều lượt do kiểm tra độc lập phát hiện (05/12/2026)
và các biến thể tiếng Việt tự nhiên / dân gian mở rộng:
1. Trả lời Có/Không cho 1 câu hỏi chờ vs câu hỏi lựa chọn ("ho khan hay có đờm?").
2. Triệu chứng đã hết ("Giờ tôi hết chóng mặt rồi.") phải rời khỏi current_clauses và không đi vào model.
3. Đính chính hai chiều (phủ định -> khẳng định: "Tôi nói nhầm, hiện tại tôi có sốt.") không giữ "không sốt" mâu thuẫn.
4. Câu hỏi kiến thức chung ("Bệnh tiểu đường là gì?") đi qua luồng general_info_query, không dự đoán trên ca cũ và không làm mất ca cũ.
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
    predict_ensemble_top_k,
    process_conversation_turn,
)

DATASETS = ["symptom2disease", "symptom_to_diagnosis", "disease_symptom_extensive"]
MODELS = ["naive_bayes", "logistic_regression", "linear_svc", "random_forest", "xgboost"]


@pytest.fixture(scope="module")
def lr_s2d():
    b = load_model_bundle("symptom2disease", "logistic_regression")
    assert b is not None
    return b


def test_bug1_yes_no_maps_to_single_yesno_pending_question(lr_s2d) -> None:
    state = create_empty_dialogue_state()
    state, r1 = process_conversation_turn(
        state,
        "Tôi ho khan 3 ngày, không khó thở.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    assert r1["status"] == "ok"
    qs1 = build_clarifying_questions(r1)
    assert qs1 == ["Khi ho, bạn có tức ngực không?"]

    state, r2 = process_conversation_turn(state, "Có.", lr_s2d, "symptom2disease", "logistic_regression")
    assert r2["status"] == "ok"
    ids2 = " | ".join(extract_canonical_symptom_ids(r2["query_text"]))
    assert "chest pain" in ids2 or "chest tightness" in ids2
    assert not any("tức ngực" in q.lower() for q in build_clarifying_questions(r2))


def test_bug1_choice_question_rejects_ambiguous_yes(lr_s2d) -> None:
    state = create_empty_dialogue_state()
    state, r1 = process_conversation_turn(
        state,
        "Tôi bị ho 3 ngày.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    assert r1["status"] == "ok"
    assert build_clarifying_questions(r1) == ["Bạn ho khan hay ho có đờm?"]

    state, r2 = process_conversation_turn(state, "Có.", lr_s2d, "symptom2disease", "logistic_regression")
    assert r2["status"] == "rejected"
    assert r2["reason"] == "ambiguous_reply"


def test_bug2_resolved_symptom_removed_from_current_and_keeps_others(lr_s2d) -> None:
    state = create_empty_dialogue_state()
    state, _ = process_conversation_turn(
        state,
        "Tôi bị ho và chóng mặt.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    state, r2 = process_conversation_turn(
        state,
        "Giờ tôi hết chóng mặt rồi.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    assert r2["status"] == "ok"
    ids2 = " | ".join(extract_canonical_symptom_ids(r2["query_text"]))
    assert "cough" in ids2
    assert "dizziness" not in ids2
    assert "dizziness" in " | ".join(r2.get("past_resolved_symptoms", []))
    assert not any("chóng mặt" in q.lower() for q in build_clarifying_questions(r2))


def test_bug2_all_symptoms_resolved_returns_past_resolved_only(lr_s2d) -> None:
    state = create_empty_dialogue_state()
    state, _ = process_conversation_turn(state, "Tôi bị chóng mặt.", lr_s2d, "symptom2disease", "logistic_regression")
    state, r2 = process_conversation_turn(state, "Giờ tôi hết chóng mặt rồi.", lr_s2d, "symptom2disease", "logistic_regression")
    assert r2["status"] == "rejected"
    assert r2["reason"] == "past_resolved_only"
    assert state["active"] is False


def test_bug3_bidirectional_correction_negated_to_positive_removes_old_negation(lr_s2d) -> None:
    state = create_empty_dialogue_state()
    state, _ = process_conversation_turn(
        state,
        "Tôi bị ho và không sốt.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    state, r2 = process_conversation_turn(
        state,
        "Tôi nói nhầm, hiện tại tôi có sốt.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    assert r2["status"] == "ok"
    ids2 = " | ".join(extract_canonical_symptom_ids(r2["query_text"]))
    assert "cough" in ids2 and "fever" in ids2
    assert "không sốt" not in r2["query_text"].lower()


def test_bug4_general_info_query_does_not_predict_old_case_or_lose_state(lr_s2d) -> None:
    state = create_empty_dialogue_state()
    state, _ = process_conversation_turn(state, "Tôi bị ho.", lr_s2d, "symptom2disease", "logistic_regression")

    state, r_info = process_conversation_turn(
        state,
        "Bệnh tiểu đường là gì?",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    assert r_info["status"] == "rejected"
    assert r_info["reason"] == "general_info_query"
    assert r_info["is_general_info_query"] is True
    assert r_info["predictions"] == []
    # Ca đang trao đổi vẫn được bảo toàn
    assert state["active"] is True
    assert any("ho" in c for c in state["current_clauses"])

    # Lượt tiếp theo vẫn tiếp tục được ca ho cũ
    state, r_cont = process_conversation_turn(
        state,
        "Ho khan ba ngày rồi.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    assert r_cont["status"] == "ok"
    ids_cont = " | ".join(extract_canonical_symptom_ids(r_cont["query_text"]))
    assert "dry cough" in ids_cont


@pytest.mark.parametrize("dataset", DATASETS)
@pytest.mark.parametrize("model_key", MODELS)
def test_four_bugs_fixed_across_all_15_combinations(dataset: str, model_key: str) -> None:
    b = load_model_bundle(dataset, model_key)
    assert b is not None

    # 1. Có/Không cho 1 câu hỏi chờ
    s1 = create_empty_dialogue_state()
    s1, _ = process_conversation_turn(s1, "Tôi ho khan 3 ngày, không khó thở.", b, dataset, model_key)
    s1, r1 = process_conversation_turn(s1, "Có.", b, dataset, model_key)
    assert r1["status"] == "ok"
    assert "chest" in " | ".join(extract_canonical_symptom_ids(r1["query_text"]))

    # 2. Hết chóng mặt -> loại khỏi current, giữ ho
    s2 = create_empty_dialogue_state()
    s2, _ = process_conversation_turn(s2, "Tôi bị ho và chóng mặt.", b, dataset, model_key)
    s2, r2 = process_conversation_turn(s2, "Giờ tôi hết chóng mặt rồi.", b, dataset, model_key)
    assert r2["status"] == "ok"
    ids2 = " | ".join(extract_canonical_symptom_ids(r2["query_text"]))
    assert "cough" in ids2 and "dizziness" not in ids2

    # 3. Phủ định -> khẳng định không giữ mâu thuẫn
    s3 = create_empty_dialogue_state()
    s3, _ = process_conversation_turn(s3, "Tôi bị ho và không sốt.", b, dataset, model_key)
    s3, r3 = process_conversation_turn(s3, "Tôi nói nhầm, hiện tại tôi có sốt.", b, dataset, model_key)
    assert r3["status"] == "ok"
    assert "không sốt" not in r3["query_text"].lower()
    assert "fever" in " | ".join(extract_canonical_symptom_ids(r3["query_text"]))

    # 4. Câu hỏi kiến thức chung -> general_info_query, không mất ca cũ
    s4 = create_empty_dialogue_state()
    s4, _ = process_conversation_turn(s4, "Tôi bị ho.", b, dataset, model_key)
    s4, r4 = process_conversation_turn(s4, "Bệnh tiểu đường là gì?", b, dataset, model_key)
    assert r4["reason"] == "general_info_query"
    assert s4["active"] is True


def test_ensemble_four_bugs_consistent() -> None:
    lr = load_model_bundle("symptom2disease", "logistic_regression")
    svc = load_model_bundle("symptom2disease", "linear_svc")
    nb = load_model_bundle("symptom2disease", "naive_bayes")
    ens = [(lr, 0.4), (svc, 0.4), (nb, 0.2)]

    s = create_empty_dialogue_state()
    s, _ = process_conversation_turn(s, "Tôi bị ho và không sốt.", lr, "symptom2disease", "ensemble_top3", ensemble_bundles=ens)
    s, r_corr = process_conversation_turn(s, "Tôi nói nhầm, hiện tại tôi có sốt.", lr, "symptom2disease", "ensemble_top3", ensemble_bundles=ens)
    assert r_corr["status"] == "ok"
    assert "không sốt" not in r_corr["query_text"].lower()
    assert "fever" in " | ".join(extract_canonical_symptom_ids(r_corr["query_text"]))
    assert r_corr["active_models"] == ["logistic_regression", "linear_svc", "naive_bayes"]
