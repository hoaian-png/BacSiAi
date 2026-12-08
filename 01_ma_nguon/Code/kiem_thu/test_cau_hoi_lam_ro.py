"""Câu hỏi làm rõ phải dựa vào thông tin người dùng đã nói, không dựa vào tên bệnh dự đoán."""
import sys
import html
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ung_dung.bo_tra_loi_chatbot import (
    build_clarifying_questions,
    format_chatbot_reply,
    map_vietnamese_to_english,
    predict_ensemble_top_k,
    predict_top_k,
)
from ung_dung.bo_nap_tai_nguyen import load_model_bundle


def _result(query):
    _, matches = map_vietnamese_to_english(query)
    return {
        "status": "ok", "query_text": query, "vi_matches": matches,
        "matched_tabular_features": [], "no_feature_matched": False,
        "predictions": [{"disease": "drug reaction", "confidence": 95.0}],
        "inference_ms": 1.0,
    }


def test_mixed_cough_nausea_dizziness_has_three_relevant_questions():
    questions = build_clarifying_questions(_result("Tôi bị ho và không sốt nhưng mắc ói và chóng mặt."))
    assert len(questions) == 3
    assert any("ho" in q.lower() for q in questions)
    assert any("nôn" in q.lower() for q in questions)
    assert any("chóng mặt" in q.lower() for q in questions)
    assert not any("vị trí đau" in q.lower() or "sốt" in q.lower() for q in questions)


def test_known_cough_type_and_negative_vomiting_are_not_asked_again():
    questions = build_clarifying_questions(_result("Tôi ho khan 3 ngày, không sốt, buồn nôn nhưng không nôn."))
    assert not any("ho khan hay" in q.lower() or "đã nôn" in q.lower() or "sốt" in q.lower() for q in questions)
    assert not any("bắt đầu" in q.lower() for q in questions)


def test_nausea_without_abdominal_pain_does_not_assume_pain():
    questions = build_clarifying_questions(_result("Tôi buồn nôn, không đau bụng."))
    assert not any("vị trí đau" in q.lower() or "vùng nào" in q.lower() for q in questions)


def test_known_abdominal_location_is_not_asked_again():
    questions = build_clarifying_questions(_result("Tôi đau bụng dưới từ hôm qua, không sốt và không nôn."))
    assert not any("vị trí đau" in q.lower() or "sốt" in q.lower() or "bắt đầu" in q.lower() for q in questions)


def test_fully_described_combination_has_no_redundant_questions():
    query = ("Tôi ho khan 3 ngày, không khó thở, không tức ngực và không sốt. "
             "Buồn nôn sau cơn ho nhưng không nôn. Chóng mặt khi đứng dậy.")
    assert build_clarifying_questions(_result(query)) == []


def test_questions_do_not_follow_a_low_quality_predicted_label():
    result = _result("Tôi ho và chóng mặt.")
    expected = build_clarifying_questions(result)
    result["predictions"] = [{"disease": "gastroesophageal reflux disease", "confidence": 5.0}]
    assert build_clarifying_questions(result) == expected


def test_red_flag_does_not_delay_warning_with_routine_questions():
    result = _result("Tôi đau ngực dữ dội và khó thở.")
    result["red_flag_detected"] = True
    assert build_clarifying_questions(result) == []


def test_missing_information_is_requested_even_when_model_score_is_high():
    result = _result("Tôi ho và chóng mặt.")
    questions = build_clarifying_questions(result)
    reply = format_chatbot_reply(result, "symptom2disease", "logistic_regression")
    assert questions
    assert all(q in reply for q in questions)


@pytest.mark.parametrize("dataset", ["symptom2disease", "symptom_to_diagnosis", "disease_symptom_extensive"])
def test_real_prediction_keeps_query_for_clarification(dataset):
    query = "Tôi bị ho và không sốt nhưng mắc ói và chóng mặt."
    result = predict_top_k(load_model_bundle(dataset, "logistic_regression"), query)
    assert result["query_text"] == query
    assert len(build_clarifying_questions(result)) == 3


def test_ensemble_preserves_same_clarification_context():
    query = "Tôi bị ho và không sốt nhưng mắc ói và chóng mặt."
    lr = load_model_bundle("symptom2disease", "logistic_regression")
    nb = load_model_bundle("symptom2disease", "naive_bayes")
    single = predict_top_k(lr, query)
    ensemble = predict_ensemble_top_k([(lr, 0.5), (nb, 0.5)], query)
    assert ensemble["query_text"] == query
    assert build_clarifying_questions(single) == build_clarifying_questions(ensemble)


def test_fever_temperature_is_asked_only_when_missing():
    assert any("nhiệt độ" in q for q in build_clarifying_questions(_result("Tôi đang sốt 2 ngày.")))
    assert not any("nhiệt độ" in q for q in build_clarifying_questions(_result("Tôi đang sốt 38,5 độ trong 2 ngày.")))


def test_html_and_text_render_the_same_relevant_questions(monkeypatch):
    from ung_dung import giao_dien

    result = _result("Tôi bị ho và không sốt nhưng mắc ói và chóng mặt.")
    captured = []
    monkeypatch.setattr(giao_dien.st, "markdown", lambda content, **kwargs: captured.append(content))
    giao_dien.render_structured_prediction_card(result, "symptom2disease", "logistic_regression")
    rendered = "".join(captured)
    reply = format_chatbot_reply(result, "symptom2disease", "logistic_regression")
    for question in build_clarifying_questions(result):
        assert f"<li>{html.escape(question)}</li>" in rendered
        assert question in reply
    assert "vị trí đau" not in rendered.lower()


def test_html_hides_followup_block_when_all_details_are_known(monkeypatch):
    from ung_dung import giao_dien

    result = _result("Tôi ho khan 3 ngày, không khó thở và không tức ngực.")
    captured = []
    monkeypatch.setattr(giao_dien.st, "markdown", lambda content, **kwargs: captured.append(content))
    giao_dien.render_structured_prediction_card(result, "symptom2disease", "logistic_regression")
    assert "Cần hỏi thêm" not in "".join(captured)
