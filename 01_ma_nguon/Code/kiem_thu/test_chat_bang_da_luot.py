from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ung_dung.bo_nap_tai_nguyen import load_model_bundle
from ung_dung.bo_tra_loi_chatbot import (
    _numbered_tabular_answers,
    _tabular_questions,
    create_empty_dialogue_state,
    predict_top_k,
    process_conversation_turn,
)
from ung_dung.mo_hinh_chat_bang import specialty_probabilities


def test_sparse_gate_ignores_a_high_model_score():
    bundle = load_model_bundle("disease_symptom_extensive", "naive_bayes")
    scores = np.full(len(bundle["label_encoder"].classes_), 0.01 / 449)
    scores[0] = 0.99
    assert _tabular_questions(bundle, "Ho và sốt.", ["cough", "fever"], scores)
    assert predict_top_k(bundle, "Răng đau buốt khi ăn kem.")["reason"] == "tabular_needs_clarification"


def test_close_margin_can_withhold_at_four_features():
    bundle = load_model_bundle("disease_symptom_extensive", "naive_bayes")
    scores = np.zeros(len(bundle["label_encoder"].classes_))
    scores[:2] = [0.505, 0.495]
    assert _tabular_questions(bundle, "", ["cough", "fever", "chills", "wheezing"], scores)


def test_specialty_penalizes_cross_group_candidate():
    profiles = {"head": {"headache": .9}, "gut": {"heartburn": .6, "regurgitation": .7}}
    adjusted = specialty_probabilities(np.array([.89, .11]), ["heartburn", "regurgitation"], ["head", "gut"], profiles)
    assert adjusted[1] > adjusted[0]
    assert np.isclose(adjusted.sum(), 1)


def test_only_explicit_numbered_answers_change_the_assigned_slots():
    first = {"kind": "choice"}
    second = {"kind": "yes_no"}
    third = {"kind": "yes_no"}
    specs = [first, second, third]
    assert _numbered_tabular_answers("2: co, 3: khong", specs) == [(second, True), (third, False)]
    assert not _numbered_tabular_answers("1: co", specs)
    assert not _numbered_tabular_answers("2: co, 2: khong", specs)


def test_tabular_requires_85_percent_confidence_to_conclude():
    bundle = load_model_bundle("disease_symptom_extensive", "naive_bayes")
    feats = ["cough", "fever", "chills", "wheezing"]

    low_conf_scores = np.zeros(len(bundle["label_encoder"].classes_))
    low_conf_scores[:2] = [0.70, 0.20]
    assert _tabular_questions(bundle, "", feats, low_conf_scores)

    high_conf_scores = np.zeros(len(bundle["label_encoder"].classes_))
    high_conf_scores[:2] = [0.90, 0.05]
    assert _tabular_questions(bundle, "", feats, high_conf_scores) == []


def test_tabular_clarification_abstains_after_max_turns():
    bundle = load_model_bundle("disease_symptom_extensive", "naive_bayes")
    state = create_empty_dialogue_state()
    state, r1 = process_conversation_turn(state, "Tôi bị đau đầu và mệt mỏi.", bundle, "disease_symptom_extensive", "naive_bayes")
    assert r1["reason"] == "tabular_needs_clarification"
    state, _ = process_conversation_turn(state, "Có thêm chóng mặt", bundle, "disease_symptom_extensive", "naive_bayes")
    state, r3 = process_conversation_turn(state, "Có thêm buồn nôn", bundle, "disease_symptom_extensive", "naive_bayes")
    assert r3["reason"] == "insufficient_evidence"
    assert r3["status"] == "rejected" and not r3["predictions"]
    assert r3["low_confidence_warning"] is True
