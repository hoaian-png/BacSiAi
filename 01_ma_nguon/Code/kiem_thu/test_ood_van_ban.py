import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ung_dung.bo_tra_loi_chatbot import map_vietnamese_to_english, parse_symptom_clauses, predict_top_k
from ung_dung.bo_nap_tai_nguyen import load_model_bundle
from ung_dung.ood_van_ban import scope_score


@pytest.mark.parametrize("text", [
    "My ear hurts and I have discharge from the ear",
    "Tôi đau buốt răng hàm khi ăn đồ lạnh",
    "I fell from a ladder and my wrist is swollen",
])
def test_outside_scope_signals(text):
    assert scope_score(text) >= 2


def test_current_scope_signals_only():
    assert scope_score("Sổ mũi, hắt hơi và đau họng") == 0
    bundle = {"dataset_type": "text", "ood_scope_threshold": 2}
    result = predict_top_k(bundle, "Tôi bị đau răng, ăn đồ lạnh rất buốt")
    assert result["status"] == "rejected"
    assert result["reason"] == "out_of_scope_specialty"
    assert not result["predictions"]


def test_negation_keeps_vietnamese_intensity_and_following_clause():
    result = parse_symptom_clauses("Ăn no thì ợ chua, không ho, đau họng không dứt")
    assert "ợ chua" in result["current_text"]
    assert "đau họng" in result["current_text"]
    assert "không ho" in result["negated_text"]


def test_longest_phrase_in_unaccented_text():
    _, matches = map_vietnamese_to_english("dau rat co hong, vay vang mat ong")
    assert any("sore throat throat irritation" in match for match in matches)
    assert any("honey colored crust" in match for match in matches)
    assert not any("neck pain" in match or "yellowing of eyes" in match for match in matches)

    for text in ("Tôi bị tiêu chảy và buồn nôn", "Tôi bị tieu chay", "toi bi tieu chay"):
        _, matches = map_vietnamese_to_english(text)
        assert any("diarrhea" in match for match in matches)
        assert not any("retention of urine" in match for match in matches)


@pytest.mark.parametrize("intensity", ["không dứt", "không ngớt", "không ngừng", "không đỡ", "không giảm", "không hạ"])
def test_persistent_symptoms_are_current(intensity):
    parsed = parse_symptom_clauses(f"Tôi sốt 39 độ {intensity} kèm đau đầu, không ho.")
    assert "đau đầu" in parsed["current_text"]
    assert parsed["negated_text"] == "không ho"


def test_resolved_previous_week_is_not_translated():
    text = "Tuần trước tôi tiêu chảy nhưng nay đã hết hẳn rồi, giờ đang sốt và khó thở."
    parsed = parse_symptom_clauses(text)
    _, matches = map_vietnamese_to_english(text)
    assert "tiêu chảy" in parsed["past_resolved_text"]
    assert "tiêu chảy" not in parsed["current_text"]
    assert not any("diarrhea" in match for match in matches)
    assert any("fever" in match for match in matches)


def test_honey_crust_and_ankle_do_not_match_face_or_eyes():
    _, matches = map_vietnamese_to_english("Vảy màu vàng mật ong và phù mắt cá chân.")
    joined = " ".join(matches)
    assert "honey colored crust" in joined
    assert "ankle swelling" in joined
    assert "yellowing of eyes" not in joined and "my face" not in joined


def test_unaccented_colloquial_endocrine_symptoms():
    _, matches = map_vietnamese_to_english("Toi an nhiu, khac nuoc, di dai, sut ki, nuoc tieu co kien no bu.")
    joined = " ".join(matches)
    assert all(term in joined for term in ("hunger", "thirst", "urination", "weight loss"))


@pytest.mark.parametrize("text", [
    "Tôi chảy dịch tai và nghe kém",
    "Tôi bị nhức răng, ê buốt lúc nhai",
    "Tôi té xe và trật khớp vai",
])
def test_specialty_scope_refuses_without_prediction(text):
    bundle = {"dataset_type": "text", "ood_scope_threshold": 2}
    result = predict_top_k(bundle, text)
    assert result["reason"] == "out_of_scope_specialty"
    assert result["predictions"] == []


def test_scope_does_not_confuse_accented_prepositions():
    assert scope_score("Tôi cho rằng đau tại cổ sau khi ngủ") < 2


@pytest.fixture(scope="module")
def official_text_svc():
    return load_model_bundle("symptom2disease", "linear_svc")


@pytest.mark.parametrize(("query", "expected"), [
    ("Hôm nay tôi rát họng, nghẹt mũi, hắt hơi và người mệt rũ.", "Common Cold"),
    ("Cứ dọn phòng nhiều bụi là tôi ngứa mắt, ngứa mũi và hắt hơi.", "allergy"),
    ("Da giữa các ngón chân bị ngứa, nứt và bong da.", "Fungal infection"),
    ("Hai đầu gối có mảng vảy trắng dày, móng tay có vết rỗ.", "Psoriasis"),
])
def test_distinctive_symptoms_keep_their_context(official_text_svc, query, expected):
    result = predict_top_k(official_text_svc, query)
    assert result["status"] == "ok"
    assert result["predictions"][0]["disease"] == expected


def test_translation_preserves_context_without_inventing_symptoms():
    _, matches = map_vietnamese_to_english(
        "Tôi hắt hơi, chảy nước mắt, đau phía sau mắt và chán ăn."
    )
    terms = " ".join(match.split("→")[1] for match in matches)
    assert "sneezing" in terms and "continuous sneezing" not in terms
    assert "watery eyes" in terms and "itchy eyes" not in terms
    assert "pain behind the eyes" in terms
    assert "loss of appetite" in terms and "fatigued" not in terms


@pytest.mark.parametrize(("query", "term"), [
    ("Tôi bị ngứa vùng bẹn khi mặc đồ chật.", "itching in groin"),
    ("Da bị lở loét kẽ chân.", "sores between toes"),
    ("Toi thay ngua sau khi dung khang sinh.", "after taking antibiotics"),
    ("Bé bị sốt dai dẳng từ đầu tuần.", "persistent fever"),
])
def test_translation_keeps_location_exposure_and_duration(query, term):
    _, matches = map_vietnamese_to_english(query)
    assert any(term == match.split("→")[1].strip() for match in matches)


def test_fracture_hand_triggers_out_of_scope(official_text_svc):
    res = predict_top_k(official_text_svc, "đau tay gãy tay")
    assert res["status"] == "rejected"
    assert res["reason"] == "out_of_scope_specialty"
