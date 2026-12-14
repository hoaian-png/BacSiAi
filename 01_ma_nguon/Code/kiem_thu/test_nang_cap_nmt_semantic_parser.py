"""
Bộ kiểm thử hồi quy cho gói nâng cấp hoàn chỉnh:
1. 4 lỗi biên Parser & hội thoại nhiều lượt (05/12/2026): chưa rõ, phủ định qua dấu phẩy, đổi người bệnh, giữ chi tiết quan hệ.
2. Bao phủ tiếng Việt cho hai nhánh văn bản và kiểm tra hiển thị dự phòng cho nhánh bảng.
3. Dịch máy offline VietAI/envit5-translation (có dấu vs không dấu), Semantic Matching 377 cột Tabular, và ngưỡng OOD.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "01_ma_nguon" / "Code"))

from ung_dung.bo_nap_tai_nguyen import load_model_bundle  # noqa: E402
from ung_dung.bo_tra_loi_chatbot import (  # noqa: E402
    DISEASE_DESC_VI,
    DISEASE_VI_MAP,
    _evaluate_confidence_gating,
    _sanitize_nmt_no_disease_leak,
    build_clarifying_questions,
    create_empty_dialogue_state,
    extract_canonical_symptom_ids,
    parse_symptom_clauses,
    predict_top_k,
    prepare_english_model_input,
    process_conversation_turn,
    text_to_tabular_vector,
)
from ung_dung.nlp_offline import is_nmt_available, is_semantic_available, semantic_match_tabular_features  # noqa: E402


@pytest.fixture(scope="module")
def lr_s2d():
    b = load_model_bundle("symptom2disease", "logistic_regression")
    assert b is not None
    return b


@pytest.fixture(scope="module")
def lr_tab():
    b = load_model_bundle("disease_symptom_extensive", "logistic_regression")
    assert b is not None
    return b


def test_disease_localization_and_fallback_cover_published_labels() -> None:
    from ung_dung.bo_tra_loi_chatbot import get_disease_description, get_disease_display_name

    for ds, expected_total in (
        ("symptom2disease", 24), ("symptom_to_diagnosis", 22), ("disease_symptom_extensive", 450)
    ):
        bundle = load_model_bundle(ds, "logistic_regression")
        assert bundle is not None
        labels = {str(c).lower() for c in bundle["label_encoder"].classes_}
        assert len(labels) == expected_total
        if bundle["dataset_type"] == "text":
            assert labels <= DISEASE_VI_MAP.keys()
            assert labels <= DISEASE_DESC_VI.keys()
        for disease in labels:
            assert get_disease_display_name(disease) == DISEASE_VI_MAP.get(disease, disease)
            assert get_disease_description(disease).strip()
            if disease in DISEASE_DESC_VI:
                assert get_disease_description(disease) == DISEASE_DESC_VI[disease]


def test_edge1_uncertain_reply_not_asserted_or_negated(lr_s2d) -> None:
    parsed = parse_symptom_clauses("Tôi không chắc có sốt hay không.")
    assert "fever" not in " ".join(extract_canonical_symptom_ids(parsed["current_text"]))
    assert "fever" not in " ".join(extract_canonical_symptom_ids(parsed["negated_text"]))
    assert "fever" in " ".join(parsed["uncertain_symptoms"])

    s = create_empty_dialogue_state()
    s, _ = process_conversation_turn(s, "Tôi ho khan 3 ngày, không khó thở.", lr_s2d, "symptom2disease", "logistic_regression")
    s, r2 = process_conversation_turn(s, "Dạ, tôi chưa rõ có tức ngực không.", lr_s2d, "symptom2disease", "logistic_regression")
    assert r2["status"] == "ok"
    ids2 = " | ".join(extract_canonical_symptom_ids(r2["query_text"]))
    assert "chest" not in ids2
    assert "không tức ngực" not in r2["query_text"].lower()
    assert any("tức ngực" in u.lower() for u in s["uncertain_clauses"])


def test_edge2_negation_does_not_leak_across_comma_to_dizziness(lr_s2d) -> None:
    s = create_empty_dialogue_state()
    s, _ = process_conversation_turn(
        s,
        "Tôi bị ho và không sốt nhưng mắc ói và chóng mặt.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    s, r2 = process_conversation_turn(
        s,
        "Ho có đờm, chưa ói, xây xẩm mỗi khi đứng dậy.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    assert r2["status"] == "ok"
    ids2 = " | ".join(extract_canonical_symptom_ids(r2["query_text"]))
    assert "dizziness" in ids2
    assert "vomiting" not in ids2


def test_edge3_patient_subject_switch_blocked_without_merging(lr_s2d) -> None:
    s = create_empty_dialogue_state()
    s, r1 = process_conversation_turn(s, "Tôi bị ho và chóng mặt.", lr_s2d, "symptom2disease", "logistic_regression")
    assert r1["status"] == "ok"
    assert s["subject_role"] == "self"

    s_after, r2 = process_conversation_turn(s, "Con tôi bị đau bụng dưới.", lr_s2d, "symptom2disease", "logistic_regression")
    assert r2["status"] == "rejected"
    assert r2["reason"] == "subject_switch_confirmation"
    # Ca cũ vẫn giữ nguyên, không bị trộn "đau bụng dưới"
    cur_text = ", ".join(s_after["current_clauses"])
    assert "đau bụng dưới" not in cur_text.lower()
    assert "ho" in cur_text.lower()


def test_edge4_answered_relational_detail_not_erased_on_reconfirm(lr_s2d) -> None:
    s = create_empty_dialogue_state()
    s, r1 = process_conversation_turn(
        s,
        "Tôi ho khan 3 ngày và buồn nôn, không nôn, không khó thở và không tức ngực.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    assert r1["status"] == "ok"
    assert build_clarifying_questions(r1, state=s) == ["Buồn nôn có xuất hiện ngay sau cơn ho không?"]

    s, r2 = process_conversation_turn(s, "Không.", lr_s2d, "symptom2disease", "logistic_regression")
    assert r2["status"] == "ok"
    assert not any("sau cơn ho" in q.lower() for q in build_clarifying_questions(r2, state=s))

    s, r3 = process_conversation_turn(s, "Buồn nôn vẫn còn.", lr_s2d, "symptom2disease", "logistic_regression")
    assert r3["status"] == "ok"
    assert any("không sau cơn ho" in c.lower() for c in s["negated_clauses"])
    assert not any("sau cơn ho" in q.lower() for q in build_clarifying_questions(r3, state=s))


def test_nmt_offline_and_unaccented_safety(lr_s2d) -> None:
    # Câu không dấu không được dịch bậy thành "The sky is high"
    prep_unaccented = prepare_english_model_input("bi sot cao dau dau buon non phat ban", "bi sot cao dau dau buon non phat ban")
    assert prep_unaccented["nmt_english_text"] is None
    assert "high fever" in prep_unaccented["model_text"].lower()

    if is_nmt_available():
        res = predict_top_k(lr_s2d, "Tôi bị sốt cao, đau hốc mắt và nổi phát ban đỏ.")
        assert res["status"] == "ok"
        assert res["nmt_english_text"]
        assert "fever" in res["nmt_english_text"].lower()


def test_semantic_tabular_matching_preserves_zero_train(lr_tab) -> None:
    if is_semantic_available():
        hits = semantic_match_tabular_features("painful swallowing, low-grade fever", lr_tab["feature_cols"], threshold=0.72)
        assert "difficulty in swallowing" in hits
        assert "fever" in hits

        # Kiểm tra đường xử lý zero-train khi có semantic matching.
        res = predict_top_k(lr_tab, "Tôi bị sưng khớp.")
        assert res["status"] == "rejected"
        assert res["reason"] == "unsupported_zero_train_features"
        assert "joint swelling" in res["unsupported_features"]


def test_ood_confidence_gating_thresholds() -> None:
    # Phân bố đều sát mức ngẫu nhiên (24 lớp) -> hard_reject
    uniform_24 = np.full(24, 1.0 / 24.0)
    g_uni = _evaluate_confidence_gating(uniform_24, "text")
    assert g_uni["hard_reject"] is True
    assert g_uni["low_confidence_warning"] is True

    # Độ tin cậy thấp nhưng có chênh lệch vừa -> ok kèm low_confidence_warning
    low_24 = np.full(24, 0.03)
    low_24[0] = 0.25
    low_24[1] = 0.14
    low_24 /= low_24.sum()
    g_low = _evaluate_confidence_gating(low_24, "text")
    assert g_low["hard_reject"] is False
    assert g_low["low_confidence_warning"] is True


def test_migraine_jaundice_arthritis_and_hemorrhoids_alignment() -> None:
    svc_s2d = load_model_bundle("symptom2disease", "linear_svc")
    assert svc_s2d is not None

    cases = [
        ("Tôi bị đau nửa đầu, buồn nôn và sợ ánh sáng.", "migraine"),
        ("Tôi bị vàng da, mệt mỏi, chán ăn và nước tiểu sẫm màu.", "jaundice"),
        ("Tôi bị đau khớp gối, sưng khớp và cứng khớp buổi sáng.", "arthritis"),
    ]
    for query, expected_en in cases:
        res = predict_top_k(svc_s2d, query, top_k=3)
        assert res["status"] == "ok"
        assert res["predictions"][0]["disease"].strip().lower() == expected_en

    res_hem = predict_top_k(svc_s2d, "Tôi hay bị chảy máu hậu môn, đau rát khi đi vệ sinh và thấy búi trĩ sa.", top_k=3)
    assert res_hem["status"] == "ok"
    assert not res_hem["no_feature_matched"]


def test_sanitize_nmt_removes_hallucinated_taste_smell_and_duplicates() -> None:
    raw = "I have fever, cough, shortness of breath, loss of taste fever cough, joint pain"
    cleaned = _sanitize_nmt_no_disease_leak(raw, "sốt, ho, khó thở, đau khớp")
    assert "loss of taste" not in cleaned.lower()
    assert cleaned == "I have fever, cough, shortness of breath, joint pain"

    # Khi người dùng thực sự nói mất vị giác thì phải giữ lại
    kept = _sanitize_nmt_no_disease_leak("I have fever, loss of taste", "Tôi bị sốt và mất vị giác")
    assert "loss of taste" in kept.lower()

    # Khử cụm nối dính đuôi cũ ("broken hand pain behind the eyes skin rash")
    mashed = "high fever, headache, red rash, orbital pain, feverish rash, hand pain, broken hand pain behind the eyes skin rash"
    unmashed = _sanitize_nmt_no_disease_leak(mashed, "sốt cao, đau đầu, phát ban đỏ, đau hốc mắt, đau tay gãy tay")
    assert unmashed == "high fever, headache, red rash, orbital pain, feverish rash, hand pain, broken hand"


def test_single_generic_cough_asks_clarification_before_concluding() -> None:
    svc_s2d = load_model_bundle("symptom2disease", "linear_svc")
    assert svc_s2d is not None
    r_cough = predict_top_k(svc_s2d, "ho", top_k=3)
    assert r_cough["status"] == "ok"
    assert r_cough["reason"] == "text_needs_clarification"

    # Dưới 60% dù nhiều triệu chứng vẫn phải hỏi thêm
    r_ambig = predict_top_k(svc_s2d, "Tôi bị ho có đờm đặc, sốt cao, ớn lạnh và khó thở.", top_k=3)
    assert r_ambig["status"] == "ok"
    assert r_ambig["reason"] == ("text_needs_clarification" if r_ambig["predictions"][0]["confidence"] < 60.0 else "ok")

    # Trên 60% với nhiều triệu chứng -> kết luận bình thường
    r_clear = predict_top_k(svc_s2d, "Tôi bị đau nửa đầu dữ dội giật theo nhịp mạch, kèm buồn nôn, mờ mắt và sợ ánh sáng mạnh.", top_k=3)
    assert r_clear["status"] == "ok"
    assert r_clear["predictions"][0]["confidence"] >= 60.0
    assert r_clear["reason"] == "ok"
