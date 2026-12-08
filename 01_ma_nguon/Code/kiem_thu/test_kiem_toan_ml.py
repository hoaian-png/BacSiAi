"""Regression cases found during the 2026-12-03 audit.

These tests intentionally expose unresolved defects; do not mark them xfail.
Run: 01_ma_nguon/Code/.venv/Scripts/python.exe -m pytest 01_ma_nguon/Code/kiem_thu/test_kiem_toan_ml.py -q
"""
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "01_ma_nguon" / "Code"))

from ung_dung.bo_nap_tai_nguyen import load_experiment_metrics, load_model_bundle
from ung_dung.bo_tra_loi_chatbot import (
    get_disease_display_name,
    map_vietnamese_to_english,
    predict_batch_dataframe,
    predict_top_k,
    text_to_tabular_vector,
)


@pytest.fixture(scope="module")
def tabular_bundle():
    return load_model_bundle("disease_symptom_extensive", "logistic_regression")


@pytest.mark.parametrize("text", ["Tôi không ho, không sốt.", "no cough and no fever"])
def test_negated_symptoms_are_not_positive(text, tabular_bundle):
    _, matched = text_to_tabular_vector(text, tabular_bundle["feature_cols"])
    assert not {"cough", "fever"}.intersection(matched), matched


def test_healthy_phrase_does_not_match_cough():
    _, matched = map_vietnamese_to_english("Tôi khoẻ mạnh")
    assert not matched, matched


def test_positive_symptom_after_negation_is_preserved(tabular_bundle):
    _, matched = text_to_tabular_vector("Tôi không ho nhưng sốt cao", tabular_bundle["feature_cols"])
    assert "fever" in matched, matched
    assert "cough" not in matched, matched


def test_english_symptom_does_not_add_cough(tabular_bundle):
    _, matched = text_to_tabular_vector("shortness of breath", tabular_bundle["feature_cols"])
    assert "cough" not in matched, matched


def test_partial_english_word_does_not_match_ear_pain(tabular_bundle):
    _, matched = text_to_tabular_vector("heart pain", tabular_bundle["feature_cols"])
    assert "ear pain" not in matched, matched


@pytest.mark.parametrize("dataset", ["symptom2disease", "symptom_to_diagnosis"])
def test_vietnamese_csv_matches_chat(dataset):
    bundle = load_model_bundle(dataset, "logistic_regression")
    prompt = "Tôi bị sốt cao, đau đầu, phát ban đỏ và đau hốc mắt."
    chat = predict_top_k(bundle, prompt)["predictions"][0]
    batch = predict_batch_dataframe(bundle, pd.DataFrame({"text": [prompt]})).iloc[0]
    assert batch["predicted_disease"] == get_disease_display_name(chat["disease"])
    assert batch["confidence_pct"] == pytest.approx(chat["confidence"], abs=0.01)


def test_empty_csv_text_is_rejected():
    bundle = load_model_bundle("symptom2disease", "logistic_regression")
    with pytest.raises(ValueError):
        predict_batch_dataframe(bundle, pd.DataFrame({"text": [""]}))


@pytest.mark.parametrize("value", [-1, 2])
def test_nonbinary_csv_features_are_rejected(value, tabular_bundle):
    frame = pd.DataFrame(np.full((1, len(tabular_bundle["feature_cols"])), value),
                         columns=tabular_bundle["feature_cols"])
    with pytest.raises(ValueError):
        predict_batch_dataframe(tabular_bundle, frame)


def test_dummy_baseline_exists_for_all_three_datasets():
    scores = load_experiment_metrics()
    present = set(scores.loc[scores["model"] == "dummy_baseline", "dataset"])
    assert present == {"symptom2disease", "symptom_to_diagnosis", "disease_symptom_extensive"}
