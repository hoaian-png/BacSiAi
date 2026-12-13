"""
Bộ test tái hiện các lỗi kiểm toán ngày 04/12/2026:
1. Thống nhất kiểm soát 193 feature = 0 trong train giữa Chat, CSV nhị phân, Vector đầu vào và Metadata.
2. Phủ định trong câu tiếng Việt thiếu dấu và trộn dấu.
3. Phân biệt thời điểm triệu chứng: đang có vs đã hết/tiền sử vs phủ định.
4. Sàng lọc dấu hiệu nguy hiểm (red_flag_detected) xét phủ định, thời điểm, hỏi thông tin chung và câu trộn dân gian.
5. Không tự thêm triệu chứng từ tên bộ phận cơ thể đứng riêng ("bắp chân bình thường").
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "01_ma_nguon" / "Code"))

from ung_dung.bo_nap_tai_nguyen import load_model_bundle
from ung_dung.bo_tra_loi_chatbot import (
    extract_canonical_symptom_ids,
    get_tabular_supported_features,
    predict_batch_dataframe,
    predict_top_k,
)


@pytest.fixture(scope="module")
def tabular_nb():
    b = load_model_bundle("disease_symptom_extensive", "naive_bayes")
    assert b is not None
    return b


def test_csv_binary_zero_train_feature_only_is_rejected(tabular_nb) -> None:
    feat_cols = tabular_nb["feature_cols"]
    row = {c: 0 for c in feat_cols}
    row[tabular_nb["zero_train_feature_cols"][0]] = 1
    df_in = pd.DataFrame([row])
    out = predict_batch_dataframe(tabular_nb, df_in, allow_partial_rejection=True)
    assert out.loc[0, "status"] == "rejected"
    assert out.loc[0, "reason"] == "unsupported_zero_train_features"
    assert out.loc[0, "predicted_disease"] == ""


def test_mixed_supported_and_unsupported_excludes_from_vector(tabular_nb) -> None:
    res_only_cough = predict_top_k(tabular_nb, "Tôi bị ho.")
    res_with_unsupported = predict_top_k(tabular_nb, "Tôi bị ho và sưng khớp.")
    assert res_only_cough["status"] == "ok"
    assert res_with_unsupported["status"] == "ok"
    assert "joint swelling" in res_with_unsupported["unsupported_features"]
    assert "joint swelling" not in res_with_unsupported["matched_tabular_features"]
    assert res_with_unsupported["predictions"] == res_only_cough["predictions"]


def test_missing_or_mismatched_scope_metadata_raises(tabular_nb) -> None:
    bad_bundle = dict(tabular_nb)
    bad_bundle.pop("supported_feature_cols", None)
    bad_bundle.pop("zero_train_feature_cols", None)
    bad_bundle["run_id"] = "run_invalid_9999"
    with pytest.raises(ValueError):
        get_tabular_supported_features(bad_bundle)


@pytest.mark.parametrize(
    "query,must_have,must_not_have",
    [
        ("khong sot cao, chi dau bung", ["abdominal pain"], ["fever", "high fever"]),
        ("khong ho nhung van sot", ["fever"], ["cough"]),
        ("khong chi dau dau ma con buon non", ["headache", "nausea"], []),
    ],
)
def test_unaccented_negation_variants(query: str, must_have: list[str], must_not_have: list[str]) -> None:
    ids = " | ".join(extract_canonical_symptom_ids(query))
    for req in must_have:
        assert req in ids, f"Thiếu '{req}' trong '{ids}' cho câu '{query}'"
    for ban in must_not_have:
        assert ban not in ids, f"Còn '{ban}' bị cấm trong '{ids}' cho câu '{query}'"


def test_unaccented_all_negated_rejected_chat_and_csv(tabular_nb) -> None:
    q = "khong ho, khong sot"
    b_text = load_model_bundle("symptom2disease", "logistic_regression")
    res_chat = predict_top_k(b_text, q)
    assert res_chat["status"] == "rejected"
    df_out = predict_batch_dataframe(b_text, pd.DataFrame({"text": [q]}), allow_partial_rejection=True)
    assert df_out.loc[0, "status"] == "rejected"


def test_timeline_past_resolved_vs_current() -> None:
    # 1. Tiền sử có buồn nôn, đã hết nôn, chỉ còn chóng mặt và nhức đầu
    q1 = "Mấy hôm trước có buồn nôn nhưng nay đã hết nôn, vẫn còn chóng mặt và nhức đầu."
    b = load_model_bundle("symptom2disease", "logistic_regression")
    r1 = predict_top_k(b, q1)
    cur1 = " | ".join(extract_canonical_symptom_ids(q1))
    assert "dizziness" in cur1 and "headache" in cur1
    assert "nausea" not in cur1 and "vomiting" not in cur1
    assert any("nausea" in s or "vomiting" in s for s in r1.get("past_resolved_symptoms", []))

    # 2. Hết cả buồn nôn và nôn, chỉ còn chóng mặt
    q2 = "Trước có buồn nôn, nay hết cả buồn nôn và nôn, chỉ còn chóng mặt."
    cur2 = " | ".join(extract_canonical_symptom_ids(q2))
    r2 = predict_top_k(b, q2)
    assert "dizziness" in cur2
    assert "nausea" not in cur2 and "vomiting" not in cur2
    assert any("nausea" in s for s in r2.get("past_resolved_symptoms", []))

    # 3. Đã hết nôn nhưng vẫn buồn nôn
    q3 = "Đã hết nôn nhưng vẫn buồn nôn."
    cur3 = " | ".join(extract_canonical_symptom_ids(q3))
    r3 = predict_top_k(b, q3)
    assert "nausea" in cur3 and "vomiting" not in cur3
    assert any("vomiting" in s for s in r3.get("past_resolved_symptoms", []))

    # 4. Hôm qua sốt, hôm nay hết sốt nhưng còn đau đầu
    q4 = "Hôm qua sốt, hôm nay hết sốt nhưng còn đau đầu."
    cur4 = " | ".join(extract_canonical_symptom_ids(q4))
    r4 = predict_top_k(b, q4)
    assert "headache" in cur4 and "fever" not in cur4
    assert any("fever" in s for s in r4.get("past_resolved_symptoms", []))


def test_red_flag_respects_negation_timeline_and_general_question() -> None:
    b = load_model_bundle("symptom2disease", "logistic_regression")

    # Khẳng định -> True
    r_pos = predict_top_k(b, "Tôi đau thắt ngực dữ dội, khó thở và vã mồ hôi lạnh.")
    assert r_pos["red_flag_detected"] is True

    # Phủ định -> False
    r_neg = predict_top_k(b, "Tôi không đau ngực dữ dội, không ngất xỉu, chỉ bị ngứa.")
    assert r_neg["red_flag_detected"] is False

    # Đã hết -> False
    r_past = predict_top_k(b, "Hôm qua có đau ngực dữ dội nhưng nay đã hết đau ngực.")
    assert r_past["red_flag_detected"] is False

    # Câu hỏi thông tin chung -> False
    r_info = predict_top_k(b, "Đau ngực dữ dội và ngất xỉu là dấu hiệu của bệnh gì?")
    assert r_info["red_flag_detected"] is False

    # Trúng gió + méo miệng / yếu liệt -> vẫn phải sàng lọc red_flag_detected=True
    r_folk_rf = predict_top_k(b, "Người nhà tôi bị trúng gió, méo miệng và yếu liệt nửa người.")
    assert r_folk_rf["red_flag_detected"] is True


def test_body_part_alone_does_not_add_symptom() -> None:
    assert "leg pain" not in " | ".join(extract_canonical_symptom_ids("Tôi chỉ thấy bắp chân bình thường, chưa có gì khác."))
    assert "leg pain" in " | ".join(extract_canonical_symptom_ids("Bắp chân bị đau."))
    assert "cramps and spasms" in " | ".join(extract_canonical_symptom_ids("Bắp chân bị vọp bẻ."))
    ids_kb = " | ".join(extract_canonical_symptom_ids("Tay chân bị kiến bò."))
    assert "paresthesia" in ids_kb and "urine" not in ids_kb
