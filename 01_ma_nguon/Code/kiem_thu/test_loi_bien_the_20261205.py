"""
Bộ test tái hiện 4 lỗi biến thể hội thoại nhiều lượt (05/12/2026):
1. Tách cụm nối "kèm", "kèm theo", "với", "cùng" để không xóa nhầm triệu chứng không liên quan.
2. Chuẩn hóa lời đáp có từ lễ phép ("Dạ không.", "Không ạ.", "Vâng, có.", "Có ạ.") cho câu yes_no đơn; từ chối từ lễ phép đứng riêng.
3. Nhận diện tín hiệu đã hết ở cuối câu ("Chóng mặt hết rồi.", "Giờ không còn chóng mặt nữa.") mà vẫn giữ "chưa hết", "vẫn còn", "hết sức chóng mặt".
4. Không gán `yes_no` cho câu nhiều ý ("Ngoài đau bụng, bạn có buồn nôn hoặc nôn không?" -> "Có." phải hỏi làm rõ, không tự thêm nausea).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "01_ma_nguon" / "Code"))

from ung_dung.bo_nap_tai_nguyen import load_model_bundle
from ung_dung.bo_tra_loi_chatbot import (
    build_clarifying_questions,
    create_empty_dialogue_state,
    extract_canonical_symptom_ids,
    process_conversation_turn,
)

DATASETS = ["symptom2disease", "symptom_to_diagnosis", "disease_symptom_extensive"]
MODELS = ["naive_bayes", "logistic_regression", "linear_svc", "random_forest", "xgboost"]


@pytest.fixture(scope="module")
def lr_s2d():
    b = load_model_bundle("symptom2disease", "logistic_regression")
    assert b is not None
    return b


@pytest.mark.parametrize(
    "init_query,followup",
    [
        ("Tôi bị ho kèm chóng mặt.", "Giờ tôi hết chóng mặt rồi."),
        ("Tôi bị ho kèm theo chóng mặt.", "Tôi nói nhầm, tôi không chóng mặt."),
        ("Tôi bị ho với chóng mặt.", "Giờ tôi hết chóng mặt rồi."),
        ("Tôi bị ho cùng chóng mặt.", "Tôi nói nhầm, tôi không chóng mặt."),
    ],
)
def test_var1_connectors_do_not_drop_unrelated_symptom(lr_s2d, init_query: str, followup: str) -> None:
    s = create_empty_dialogue_state()
    s, r1 = process_conversation_turn(s, init_query, lr_s2d, "symptom2disease", "logistic_regression")
    assert r1["status"] == "ok"

    s, r2 = process_conversation_turn(s, followup, lr_s2d, "symptom2disease", "logistic_regression")
    assert r2["status"] == "ok"
    ids2 = " | ".join(extract_canonical_symptom_ids(r2["query_text"]))
    assert "cough" in ids2
    assert "dizziness" not in ids2
    assert not any("chóng mặt" in q.lower() for q in build_clarifying_questions(r2))


@pytest.mark.parametrize(
    "reply,expect_chest_present,expect_no_chest_neg",
    [
        ("Dạ không.", False, True),
        ("Không ạ.", False, True),
        ("Vâng, có.", True, False),
        ("Có ạ.", True, False),
    ],
)
def test_var2_polite_short_replies_on_single_yesno(lr_s2d, reply: str, expect_chest_present: bool, expect_no_chest_neg: bool) -> None:
    s = create_empty_dialogue_state()
    s, _ = process_conversation_turn(s, "Tôi ho khan 3 ngày, không khó thở.", lr_s2d, "symptom2disease", "logistic_regression")
    assert build_clarifying_questions(
        {"status": "ok", "query_text": "tôi ho khan 3 ngày, không khó thở"}
    ) == ["Khi ho, bạn có tức ngực không?"]

    s, r2 = process_conversation_turn(s, reply, lr_s2d, "symptom2disease", "logistic_regression")
    assert r2["status"] == "ok"
    ids2 = " | ".join(extract_canonical_symptom_ids(r2["query_text"]))
    if expect_chest_present:
        assert "chest pain" in ids2 or "chest tightness" in ids2
    else:
        assert "chest" not in ids2
    if expect_no_chest_neg:
        assert "không tức ngực" in r2["query_text"].lower()
    assert not any("tức ngực" in q.lower() for q in build_clarifying_questions(r2))


def test_var2_polite_particle_alone_does_not_confirm_symptom(lr_s2d) -> None:
    s = create_empty_dialogue_state()
    s, _ = process_conversation_turn(s, "Tôi ho khan 3 ngày, không khó thở.", lr_s2d, "symptom2disease", "logistic_regression")
    s, r2 = process_conversation_turn(s, "Dạ.", lr_s2d, "symptom2disease", "logistic_regression")
    assert r2["status"] == "rejected"
    assert r2["reason"] == "ambiguous_reply"


@pytest.mark.parametrize(
    "followup",
    [
        "Chóng mặt hết rồi.",
        "Giờ không còn chóng mặt nữa.",
    ],
)
def test_var3_trailing_resolved_or_no_longer_present(lr_s2d, followup: str) -> None:
    s = create_empty_dialogue_state()
    s, _ = process_conversation_turn(s, "Tôi bị ho và chóng mặt.", lr_s2d, "symptom2disease", "logistic_regression")
    s, r2 = process_conversation_turn(s, followup, lr_s2d, "symptom2disease", "logistic_regression")
    assert r2["status"] == "ok"
    ids2 = " | ".join(extract_canonical_symptom_ids(r2["query_text"]))
    assert "cough" in ids2
    assert "dizziness" not in ids2
    assert not any("chóng mặt" in q.lower() for q in build_clarifying_questions(r2))


def test_var3_ongoing_and_intensifier_preserved(lr_s2d) -> None:
    s = create_empty_dialogue_state()
    s, r1 = process_conversation_turn(s, "Tôi ho chưa hết và hết sức chóng mặt.", lr_s2d, "symptom2disease", "logistic_regression")
    assert r1["status"] == "ok"
    ids1 = " | ".join(extract_canonical_symptom_ids(r1["query_text"]))
    assert "cough" in ids1 and "dizziness" in ids1


def test_var4_multi_intent_question_does_not_auto_assign_nausea(lr_s2d) -> None:
    s = create_empty_dialogue_state()
    s, r1 = process_conversation_turn(
        s,
        "Tôi bị đau bụng quanh rốn 3 ngày, không tiêu chảy.",
        lr_s2d,
        "symptom2disease",
        "logistic_regression",
    )
    assert r1["status"] == "ok"
    qs1 = build_clarifying_questions(r1)
    assert qs1 == ["Ngoài đau bụng, bạn có buồn nôn hoặc nôn không?"]

    s, r2 = process_conversation_turn(s, "Có.", lr_s2d, "symptom2disease", "logistic_regression")
    assert r2["status"] == "rejected"
    assert r2["reason"] == "ambiguous_reply"
    ids_state = " | ".join(extract_canonical_symptom_ids(", ".join(s["current_clauses"])))
    assert "nausea" not in ids_state and "vomiting" not in ids_state


@pytest.mark.parametrize("dataset", DATASETS)
@pytest.mark.parametrize("model_key", MODELS)
def test_four_variants_across_all_15_combinations(dataset: str, model_key: str) -> None:
    b = load_model_bundle(dataset, model_key)
    assert b is not None

    # 1. Ho kèm chóng mặt -> hết chóng mặt
    s1 = create_empty_dialogue_state()
    s1, _ = process_conversation_turn(s1, "Tôi bị ho kèm chóng mặt.", b, dataset, model_key)
    s1, r1 = process_conversation_turn(s1, "Giờ tôi hết chóng mặt rồi.", b, dataset, model_key)
    assert r1["status"] == "ok"
    ids1 = " | ".join(extract_canonical_symptom_ids(r1["query_text"]))
    assert "cough" in ids1 and "dizziness" not in ids1

    # 2. Dạ không cho tức ngực
    s2 = create_empty_dialogue_state()
    s2, _ = process_conversation_turn(s2, "Tôi ho khan 3 ngày, không khó thở.", b, dataset, model_key)
    s2, r2 = process_conversation_turn(s2, "Dạ không.", b, dataset, model_key)
    assert r2["status"] == "ok"
    assert "không tức ngực" in r2["query_text"].lower()

    # 3. Chóng mặt hết rồi
    s3 = create_empty_dialogue_state()
    s3, _ = process_conversation_turn(s3, "Tôi bị ho và chóng mặt.", b, dataset, model_key)
    s3, r3 = process_conversation_turn(s3, "Chóng mặt hết rồi.", b, dataset, model_key)
    assert r3["status"] == "ok"
    ids3 = " | ".join(extract_canonical_symptom_ids(r3["query_text"]))
    assert "cough" in ids3 and "dizziness" not in ids3

    # 4. Câu nhiều ý "buồn nôn hoặc nôn" -> "Có." bị từ chối mơ hồ (dùng đau bụng dưới để cả 3 bộ dữ liệu đều có đặc trưng hỗ trợ)
    s4 = create_empty_dialogue_state()
    s4, r4_init = process_conversation_turn(s4, "Tôi bị đau bụng dưới 3 ngày, không tiêu chảy.", b, dataset, model_key)
    assert r4_init["status"] == "ok"
    s4, r4 = process_conversation_turn(s4, "Có.", b, dataset, model_key)
    assert r4["status"] == "rejected" and r4["reason"] == "ambiguous_reply"
    assert "nausea" not in " | ".join(extract_canonical_symptom_ids(", ".join(s4["current_clauses"])))


@pytest.mark.parametrize("dataset", DATASETS)
def test_four_variants_ensemble_per_dataset(dataset: str) -> None:
    lr = load_model_bundle(dataset, "logistic_regression")
    svc = load_model_bundle(dataset, "linear_svc")
    nb = load_model_bundle(dataset, "naive_bayes")
    ens = [(lr, 0.4), (svc, 0.4), (nb, 0.2)]

    s = create_empty_dialogue_state()
    s, _ = process_conversation_turn(s, "Tôi bị ho kèm chóng mặt.", lr, dataset, "ensemble_top3", ensemble_bundles=ens)
    s, r = process_conversation_turn(s, "Chóng mặt hết rồi.", lr, dataset, "ensemble_top3", ensemble_bundles=ens)
    assert r["status"] == "ok"
    ids = " | ".join(extract_canonical_symptom_ids(r["query_text"]))
    assert "cough" in ids and "dizziness" not in ids
