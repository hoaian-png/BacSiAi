from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ung_dung.bo_nap_tai_nguyen import load_model_bundle
from ung_dung.bo_tra_loi_chatbot import (
    create_empty_dialogue_state,
    get_disease_display_name,
    predict_top_k,
    process_conversation_turn,
    text_to_tabular_vector,
)


@pytest.fixture(scope="module")
def bundle():
    return load_model_bundle("disease_symptom_extensive", "naive_bayes")


@pytest.mark.parametrize(("question", "expected", "excluded"), [
    ("Tieu rat, nuoc tieu duc, khong sot.", {"painful urination", "unusual color or odor to urine"}, {"fever"}),
    ("Ăn kem thì đau buốt răng, nướu sưng đau.", {"toothache", "gum pain"}, {"jaw pain"}),
    ("Tôi đau khớp ngón chân cái, ngón chân sưng.", {"foot or toe pain", "foot or toe swelling"}, {"ankle pain"}),
    ("Đau cổ họng kèm ho ra đờm.", {"sore throat", "coughing up sputum"}, {"neck pain"}),
    ("Sweling of scrotum and nausea.", {"swelling of scrotum", "nausea"}, {"swelling of neck"}),
    ("Răng hàm có một lỗ, lúc nhai đồ cứng thì nhức.", {"toothache"}, {"gum pain"}),
    ("Răng hàm bị mẻ. Hôm nay tôi đau bụng.", set(), {"toothache"}),
    ("Tai đau và tôi bắt đầu sốt từ hôm qua.", {"fever", "ear pain"}, set()),
    ("Từ hôm qua tôi sốt nhưng nay khỏi rồi.", set(), {"fever"}),
    ("Một mắt không nhắm kín, khóe miệng bị lệch.", {"abnormal movement of eyelid", "symptoms of the face"}, set()),
    ("Bụng dưới quặn từng lúc, người nôn nao.", {"lower abdominal pain", "nausea"}, {"vomiting"}),
    ("Từ hôm qua tôi không đau răng, chỉ hơi sốt.", {"fever"}, {"toothache"}),
    ("Tôi đau cạnh ngón cái gần cổ tay, nhất là lúc mở chai.", {"wrist pain"}, {"foot or toe pain"}),
    ("Cổ tay bên ngón cái nhói lúc xách đồ.", {"wrist pain"}, {"foot or toe pain"}),
    ("Ngón chân thứ hai hơi đỏ, sưng và nóng.", {"foot or toe swelling"}, {"wrist swelling"}),
])
def test_tabular_vocabulary(bundle, question, expected, excluded):
    vector, columns = text_to_tabular_vector(question, bundle["feature_cols"], nmt_en_text="")
    assert expected <= set(columns)
    assert not excluded.intersection(columns)
    assert vector.sum() == len(columns)


def test_tabular_names_cover_model_labels(bundle):
    classes = bundle["label_encoder"].classes_
    assert len(classes) == 450
    assert all(get_disease_display_name(label).casefold() != label.casefold() for label in classes)


def test_sparse_case_accepts_answer_in_same_session(bundle):
    args = (bundle, "disease_symptom_extensive", "naive_bayes")
    state, first = process_conversation_turn(create_empty_dialogue_state(), "Tôi tiểu buốt.", *args)
    assert first["reason"] == "tabular_needs_clarification"
    assert first["matched_tabular_features"] == ["painful urination"]
    spec = state["pending_question_specs"][0]
    assert spec["kind"] == "yes_no"
    state, second = process_conversation_turn(state, "Có", *args)
    assert len(second["matched_tabular_features"]) >= 2
    assert state["turn_count"] == 2


@pytest.mark.parametrize("text", ["Chào bạn.", "Tôi khỏe, không có triệu chứng.",
                                 "Tuần trước đau tai nhưng nay đã hết hẳn rồi.",
                                 "Tôi từng ho nhưng khỏi rồi, bây giờ khỏe."])
def test_tabular_no_current_symptoms(bundle, text):
    result = predict_top_k(bundle, text)
    assert result["status"] == "rejected"
    assert not result["predictions"]
