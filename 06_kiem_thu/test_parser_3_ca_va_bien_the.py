"""
Bộ test tái hiện 3 lỗi parser (Ca A, Ca B, Ca C) và các biến thể đối chứng (có dấu, thiếu dấu, trộn dấu):
- Ca A: "Tôi đau ngực dữ dội và khó thở, có nguy hiểm không?"
- Ca B: "Từ hôm qua đến giờ tôi vẫn sốt cao liên tục."
- Ca C: "Tôi hết sức mệt mỏi, người cứ lả đi."
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "01_ma_nguon"))

from ung_dung.bo_nap_tai_nguyen import load_model_bundle
from ung_dung.bo_tra_loi_chatbot import (
    extract_canonical_symptom_ids,
    predict_batch_dataframe,
    predict_ensemble_top_k,
    predict_top_k,
)


@pytest.fixture(scope="module")
def text_lr():
    b = load_model_bundle("symptom2disease", "logistic_regression")
    assert b is not None
    return b


def test_case_a_chest_pain_with_question_tail_triggers_red_flag(text_lr) -> None:
    q = "Tôi đau ngực dữ dội và khó thở, có nguy hiểm không?"
    res = predict_top_k(text_lr, q)
    assert res["is_general_info_query"] is False
    assert res["status"] == "ok"
    assert res["red_flag_detected"] is True
    ids = " | ".join(extract_canonical_symptom_ids(q))
    assert "chest pain" in ids and "shortness of breath" in ids


def test_case_b_from_yesterday_until_now_is_current(text_lr) -> None:
    q = "Từ hôm qua đến giờ tôi vẫn sốt cao liên tục."
    res = predict_top_k(text_lr, q)
    assert res["status"] == "ok"
    assert res["past_resolved_symptoms"] == []
    ids = " | ".join(extract_canonical_symptom_ids(q))
    assert "fever" in ids


def test_case_c_het_suc_is_intensifier_not_resolved(text_lr) -> None:
    q = "Tôi hết sức mệt mỏi, người cứ lả đi."
    res = predict_top_k(text_lr, q)
    assert res["status"] == "ok"
    assert res["past_resolved_symptoms"] == []
    ids = " | ".join(extract_canonical_symptom_ids(q))
    assert "fatigue" in ids


@pytest.mark.parametrize(
    "query,exp_general,exp_status,must_have,must_not_have,exp_past,exp_red_flag",
    [
        ("Em nhức đầu và chóng mặt, có nguy hiểm không?", False, "ok", ["headache", "dizziness"], [], [], False),
        ("Bố tôi đau ngực từ sáng đến giờ.", False, "ok", ["chest pain"], [], [], False),
        ("Đau ngực có những nguyên nhân nào?", True, "rejected", [], [], [], False),
        ("Tôi không đau ngực, chỉ muốn hỏi đau ngực là gì?", True, "rejected", [], ["chest pain"], [], False),
        ("Hôm qua tôi sốt, hôm nay vẫn sốt.", False, "ok", ["fever"], [], [], False),
        ("Hôm qua sốt nhưng hôm nay đã hết.", False, "rejected", [], ["fever"], ["fever"], False),
        ("Tôi sốt từ tối qua, đến giờ chưa hết.", False, "ok", ["fever"], [], [], False),
        ("Tôi đã hết sốt nhưng giờ lại sốt trở lại.", False, "ok", ["fever"], [], [], False),
        ("Tôi hết sức chóng mặt.", False, "ok", ["dizziness"], [], [], False),
        ("Tôi đã hết chóng mặt.", False, "rejected", [], ["dizziness"], ["dizziness"], False),
        # Biến thể thiếu dấu & trộn dấu
        ("toi dau nguc du doi va kho tho, co nguy hiem khong?", False, "ok", ["chest pain", "shortness of breath"], [], [], True),
        ("tu hom qua den gio toi van sot cao lien tuc", False, "ok", ["fever"], [], [], False),
        ("toi het suc met moi, nguoi cu la di", False, "ok", ["fatigue"], [], [], False),
        ("dau nguc co nhung nguyen nhan nao?", True, "rejected", [], [], [], False),
        ("toi da het chong mat", False, "rejected", [], ["dizziness"], ["dizziness"], False),
    ],
)
def test_contrast_and_unaccented_variants(
    text_lr,
    query: str,
    exp_general: bool,
    exp_status: str,
    must_have: list[str],
    must_not_have: list[str],
    exp_past: list[str],
    exp_red_flag: bool,
) -> None:
    res = predict_top_k(text_lr, query)
    assert res["is_general_info_query"] is exp_general
    assert res["status"] == exp_status
    assert res["red_flag_detected"] is exp_red_flag

    ids = " | ".join(extract_canonical_symptom_ids(query))
    for req in must_have:
        assert req in ids, f"Thiếu '{req}' trong '{ids}' cho '{query}'"
    for ban in must_not_have:
        assert ban not in ids, f"Còn '{ban}' bị cấm trong '{ids}' cho '{query}'"

    past_str = " | ".join(res.get("past_resolved_symptoms", []))
    for p_req in exp_past:
        assert p_req in past_str, f"Thiếu '{p_req}' trong past_resolved='{past_str}' cho '{query}'"


def test_shared_behavior_chat_batch_and_ensemble(text_lr) -> None:
    queries = [
        "Tôi đau ngực dữ dội và khó thở, có nguy hiểm không?",
        "Từ hôm qua đến giờ tôi vẫn sốt cao liên tục.",
        "Tôi hết sức mệt mỏi, người cứ lả đi.",
    ]
    df_out = predict_batch_dataframe(text_lr, pd.DataFrame({"text": queries}), allow_partial_rejection=True)
    assert list(df_out["status"]) == ["ok", "ok", "ok"]

    nb = load_model_bundle("symptom2disease", "naive_bayes")
    svc = load_model_bundle("symptom2disease", "linear_svc")
    ens_a = predict_ensemble_top_k([(text_lr, 0.4), (svc, 0.4), (nb, 0.2)], queries[0])
    assert ens_a["status"] == "ok" and ens_a["red_flag_detected"] is True
    ens_b = predict_ensemble_top_k([(text_lr, 0.4), (svc, 0.4), (nb, 0.2)], queries[1])
    assert ens_b["status"] == "ok" and ens_b["past_resolved_symptoms"] == []
