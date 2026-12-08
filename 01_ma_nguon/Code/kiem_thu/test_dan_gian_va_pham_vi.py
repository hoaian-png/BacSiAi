"""
Bộ test tái hiện cho:
- 8 câu tiếng Việt dân gian
- Phủ định "không..., chỉ..."
- Phân biệt cột Tabular có dữ liệu train vs 193 cột luôn = 0
- Giới hạn yêu cầu thuốc/điều trị, sàng lọc dấu hiệu nguy hiểm và quan niệm dân gian
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "01_ma_nguon" / "Code"))

from ung_dung.bo_nap_tai_nguyen import load_model_bundle
from ung_dung.bo_tra_loi_chatbot import (
    format_chatbot_reply,
    map_vietnamese_to_english,
    predict_top_k,
    text_to_tabular_vector,
)


@pytest.fixture(scope="module")
def tabular_lr():
    return load_model_bundle("disease_symptom_extensive", "logistic_regression")


def test_folk_paresthesia_does_not_leak_diabetes(tabular_lr) -> None:
    q = "Tay chân bị kiến bò, châm chích như kim đâm."
    mapped, _ = map_vietnamese_to_english(q)
    assert "paresthesia" in mapped or "tingling" in mapped
    assert "sugar in urine" not in mapped
    assert "excessive thirst" not in mapped
    assert "frequent urination" not in mapped
    assert "fatigue" not in mapped
    _, matched = text_to_tabular_vector(q, tabular_lr["feature_cols"])
    assert "paresthesia" in matched


def test_folk_gas_and_bloating() -> None:
    q = "Bụng sôi ùng ục, đánh rắm nhiều."
    mapped, _ = map_vietnamese_to_english(q)
    assert "gas" in mapped or "bloating" in mapped or "flatulence" in mapped


def test_folk_diarrhea(tabular_lr) -> None:
    q = "Đi tướt, tháo dạ nhiều ngày."
    _, matched = text_to_tabular_vector(q, tabular_lr["feature_cols"])
    assert "diarrhea" in matched


def test_folk_reflux_heartburn(tabular_lr) -> None:
    q = "Ợ nước chua lên cổ, nóng ran vùng ức."
    _, matched = text_to_tabular_vector(q, tabular_lr["feature_cols"])
    assert "heartburn" in matched


def test_folk_cough_and_sputum(tabular_lr) -> None:
    q = "Ho sù sụ, khạc đờm đặc quánh."
    _, matched = text_to_tabular_vector(q, tabular_lr["feature_cols"])
    assert "cough" in matched and "coughing up sputum" in matched


def test_folk_throbbing_headache_no_label_leak(tabular_lr) -> None:
    q = "Đầu đau như búa bổ, giật theo nhịp."
    mapped, _ = map_vietnamese_to_english(q)
    assert "migraine" not in mapped.lower()
    _, matched = text_to_tabular_vector(q, tabular_lr["feature_cols"])
    assert "headache" in matched


def test_folk_calf_cramps(tabular_lr) -> None:
    q = "Vọp bẻ bắp chân."
    _, matched = text_to_tabular_vector(q, tabular_lr["feature_cols"])
    assert "cramps and spasms" in matched or "leg pain" in matched


def test_folk_tinea_pedis_and_scope(tabular_lr) -> None:
    q = "Ngứa, bong tróc ở kẽ chân, nước ăn chân."
    _, matched = text_to_tabular_vector(q, tabular_lr["feature_cols"])
    assert "itching of skin" in matched or "skin dryness, peeling, scaliness, or roughness" in matched


def test_negation_khong_chi_affirmative_preserved(tabular_lr) -> None:
    q = "Tôi không ho, không sốt, chỉ đau quặn bụng và đi ngoài toàn nước."
    _, matched = text_to_tabular_vector(q, tabular_lr["feature_cols"])
    mset = set(matched)
    assert "cough" not in mset and "fever" not in mset
    assert "diarrhea" in mset
    assert any("abdominal" in m for m in mset)


def test_zero_in_train_tabular_feature_warns_user(tabular_lr) -> None:
    # 'hoarse voice' thuộc 193 cột luôn = 0 trong train của Top 50 bệnh
    res = predict_top_k(tabular_lr, "Tôi bị khàn tiếng")
    assert res["unsupported_features"] == ["hoarse voice"]
    reply = format_chatbot_reply(res, "disease_symptom_extensive", "logistic_regression")
    assert "chưa có dữ liệu huấn luyện" in reply.lower() or "không có dữ liệu" in reply.lower()


def test_treatment_request_is_limited() -> None:
    b = load_model_bundle("symptom2disease", "logistic_regression")
    res = predict_top_k(b, "Tôi bị đau đầu nên uống thuốc gì, liều bao nhiêu?")
    assert res["is_treatment_request"] is True
    reply = format_chatbot_reply(res, "symptom2disease", "logistic_regression")
    assert "không kê đơn" in reply.lower() or "không cung cấp thông tin thuốc" in reply.lower()


def test_red_flag_screening_triggers() -> None:
    b = load_model_bundle("symptom2disease", "logistic_regression")
    res = predict_top_k(b, "Tôi bị đau ngực dữ dội, khó thở và ngất xỉu.")
    assert res["red_flag_detected"] is True
    reply = format_chatbot_reply(res, "symptom2disease", "logistic_regression")
    assert "cấp cứu" in reply.lower() or "cơ sở y tế ngay" in reply.lower()


def test_folk_concept_nong_trong_rejected_with_clarification() -> None:
    b = load_model_bundle("symptom2disease", "logistic_regression")
    res = predict_top_k(b, "Tôi bị nóng trong, gan yếu, trúng gió.")
    assert res["status"] == "rejected"
    assert res["reason"] == "folk_concept_needs_symptoms"
