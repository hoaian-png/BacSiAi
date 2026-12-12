import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ung_dung.bo_tra_loi_chatbot import predict_top_k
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
