from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ung_dung.bo_tra_loi_chatbot import (
    _evaluate_confidence_gating, _score_details, _set_pending_questions, create_empty_dialogue_state,
    predict_top_k,
)
from web_local.service import get_cached_bundle, get_initial_config_payload


def test_unsupported_answer_is_never_forced_after_repeated_question():
    state = create_empty_dialogue_state()
    spec = {"slot_id": "x", "kind": "yes_no", "text": "Bạn có ho không?"}
    result = {"status": "ok", "reason": "tabular_needs_clarification",
              "predictions": [{"disease": "example"}], "tabular_clarification_specs": [spec]}
    _set_pending_questions(state, result)
    assert state["pending_questions"] == [spec["text"]]
    retry = {key: value for key, value in result.items() if key != "displayed_question_specs"}
    _set_pending_questions(state, retry)
    assert retry["reason"] == "tabular_needs_clarification"
    assert state["pending_questions"] == []
    state["turn_count"] = 2
    retry.pop("displayed_question_specs")
    _set_pending_questions(state, retry)
    assert retry["reason"] == "insufficient_evidence"
    assert retry["status"] == "rejected" and retry["predictions"] == []
    assert state["pending_questions"] == retry["displayed_question_specs"] == []


def test_score_thresholds_can_change_after_rerank():
    raw = np.array([.46, .53, .01])
    final = np.array([.84, .15, .01])
    assert _evaluate_confidence_gating(raw, "tabular")["confidence_level"] == "low"
    assert _evaluate_confidence_gating(final, "tabular")["confidence_level"] == "high"
    assert _score_details(raw, final, ["tabular_rerank"])["final_top_score"] == .84


def test_prediction_warning_and_display_share_the_reranked_distribution():
    bundle = get_cached_bundle("disease_symptom_extensive", "naive_bayes")
    n = len(bundle["label_encoder"].classes_)
    early, final = np.zeros(n), np.zeros(n)
    early[:3], final[:3] = [.46, .53, .01], [.84, .15, .01]
    module = "ung_dung.bo_tra_loi_chatbot"
    with patch(f"{module}._tabular_context_scores", return_value=early), patch(
        f"{module}.rerank_tabular", return_value=final
    ):
        result = predict_top_k(bundle, "Tôi nghẹt mũi, hắt hơi, sổ mũi và đau họng.")
    assert result["score_details"]["final_top_score"] == .84
    assert result["predictions"][0]["confidence"] == 84
    assert result["confidence_level"] == "high"
    assert not result["low_confidence_warning"]


def test_web_config_uses_official_encoder_scope():
    datasets = get_initial_config_payload()["datasets"]
    assert [entry["num_classes"] for entry in datasets.values()] == [24, 22, 450]
    assert datasets["disease_symptom_extensive"]["feature_count"] == 377
