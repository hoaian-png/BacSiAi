import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ung_dung.bo_tra_loi_chatbot import map_vietnamese_to_english, parse_symptom_clauses, predict_top_k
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
