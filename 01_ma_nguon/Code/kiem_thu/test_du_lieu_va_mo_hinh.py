"""
Bộ kiểm thử tự động (Giai đoạn 4) cho dữ liệu, chống rò rỉ dữ liệu, 15 mô hình và luồng Chatbot offline.
Chạy: pytest 01_ma_nguon/Code/kiem_thu/
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

BASE_DIR = Path(__file__).resolve().parents[3]
SRC_ROOT = BASE_DIR / "01_ma_nguon" / "Code"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from ung_dung.bo_nap_tai_nguyen import (
    list_available_models,
    load_experiment_metrics,
    load_model_bundle,
)
from ung_dung.bo_tra_loi_chatbot import (
    format_chatbot_reply,
    get_disease_display_name,
    predict_batch_dataframe,
    predict_top_k,
    text_to_tabular_vector,
)
from ung_dung.cau_hinh import DATA_PROC_DIR, DATASETS, MODELS


@pytest.mark.parametrize("dataset_key,cfg", list(DATASETS.items()))
def test_no_data_leakage_between_splits(dataset_key: str, cfg: dict) -> None:
    ds_dir = DATA_PROC_DIR / cfg["nhom"] / dataset_key
    df_tr = pd.read_csv(ds_dir / "train.csv")
    df_va = pd.read_csv(ds_dir / "val.csv")
    df_te = pd.read_csv(ds_dir / "test.csv")

    assert len(df_tr) > 0 and len(df_va) > 0 and len(df_te) > 0

    if cfg["loai"] == "text":
        s_tr = set(df_tr["text"].astype(str))
        s_va = set(df_va["text"].astype(str))
        s_te = set(df_te["text"].astype(str))
    else:
        feat_cols = [c for c in df_tr.columns if c != "label"]
        s_tr = set(pd.util.hash_pandas_object(df_tr[feat_cols], index=False).tolist())
        s_va = set(pd.util.hash_pandas_object(df_va[feat_cols], index=False).tolist())
        s_te = set(pd.util.hash_pandas_object(df_te[feat_cols], index=False).tolist())

    assert len(s_tr & s_va) == 0
    assert len(s_tr & s_te) == 0
    assert len(s_va & s_te) == 0


def test_all_15_models_present_and_loadable() -> None:
    avail = list_available_models()
    total = sum(len(v) for v in avail.values())
    assert total == 15

    for ds_key in DATASETS:
        for mk in MODELS:
            bundle = load_model_bundle(ds_key, mk)
            assert bundle is not None
            assert bundle["dataset"] == ds_key
            assert bundle["model_key"] == mk


def test_experiment_metrics_file_complete() -> None:
    df = load_experiment_metrics()
    assert df is not None
    assert len(df) >= 15
    assert set(["dataset", "model", "test_macro_f1", "test_accuracy"]).issubset(df.columns)


@pytest.mark.parametrize(
    "dataset_key,prompt",
    [
        ("symptom2disease", "Tôi bị sốt cao, đau đầu, phát ban đỏ và đau hốc mắt."),
        ("symptom_to_diagnosis", "I have high fever, headache and skin rash."),
        ("disease_symptom_extensive", "high fever headache skin rash"),
    ],
)
def test_chatbot_prediction_and_reply(dataset_key: str, prompt: str) -> None:
    bundle = load_model_bundle(dataset_key, "logistic_regression")
    assert bundle is not None
    res = predict_top_k(bundle, prompt, top_k=3)
    assert len(res["predictions"]) >= 1
    assert 0.0 <= res["predictions"][0]["confidence"] <= 100.0

    reply = format_chatbot_reply(res, dataset_key, "logistic_regression")
    assert "Lưu ý y tế" in reply
    disease = get_disease_display_name(res["predictions"][0]["disease"])
    if dataset_key == "disease_symptom_extensive":
        assert res["reason"] == "tabular_needs_clarification"
        assert "Cần thêm thông tin triệu chứng" in reply
        assert disease not in reply
    elif res["predictions"][0]["confidence"] < 60.0:
        assert res["reason"] == "text_needs_clarification"
        assert "Cần thêm thông tin triệu chứng" in reply
        assert disease not in reply
    else:
        assert disease in reply


def test_batch_prediction_tab3() -> None:
    ds_dir = DATA_PROC_DIR / "nhom_text" / "symptom2disease"
    df_sample = pd.read_csv(ds_dir / "test.csv").head(5)
    bundle = load_model_bundle("symptom2disease", "naive_bayes")
    df_out = predict_batch_dataframe(bundle, df_sample)
    assert len(df_out) == 5
    assert "predicted_disease" in df_out.columns
    assert "confidence_pct" in df_out.columns


@pytest.mark.parametrize(
    "text,must_have,must_not_have",
    [
        ("no cough, no fever, but headache", {"headache"}, {"cough", "fever"}),
        ("denies chest pain or shortness of breath", set(), {"chest pain", "shortness of breath"}),
        ("đã hết sốt nhưng vẫn ho và đau đầu", {"cough", "headache"}, {"fever"}),
    ],
)
def test_complex_negation_and_punctuation(text: str, must_have: set, must_not_have: set) -> None:
    bundle = load_model_bundle("disease_symptom_extensive", "logistic_regression")
    _, matched = text_to_tabular_vector(text, bundle["feature_cols"])
    matched_set = set(matched)
    assert must_have.issubset(matched_set), matched_set
    assert not must_not_have.intersection(matched_set), matched_set


def test_empty_input_and_no_predict_proba() -> None:
    bundle = load_model_bundle("symptom2disease", "logistic_regression")
    empty_res = predict_top_k(bundle, "   ")
    assert empty_res["empty_input"] is True
    assert empty_res["no_feature_matched"] is True

    class _NoProbaModel:
        def predict(self, X):
            return [0]

    m = bundle["model"]
    tfidf = m.named_steps["tfidf"] if hasattr(m, "named_steps") else m.calibrated_classifiers_[0].estimator.named_steps["tfidf"]
    fake_bundle = {
        "dataset_type": "text",
        "uses_raw_text_pipeline": False,
        "model": _NoProbaModel(),
        "vectorizer": tfidf,
        "label_encoder": bundle["label_encoder"],
    }
    res = predict_top_k(fake_bundle, "high fever headache")
    assert res["predictions"][0]["confidence"] is None
    reply = format_chatbot_reply(res, "symptom2disease", "no_proba_mock")
    assert "Không hỗ trợ điểm xác suất" in reply


def test_run_id_consistency_across_artifacts() -> None:
    import json
    from ung_dung.cau_hinh import RESULT_DIR

    with open(RESULT_DIR / "manifest_run.json", "r", encoding="utf-8") as f:
        manifest = json.load(f)
    run_id = manifest["run_id"]

    df_csv = pd.read_csv(RESULT_DIR / "ket_qua_15_to_hop.csv")
    df_json = load_experiment_metrics()
    assert set(df_csv["run_id"].unique()) == {run_id}
    assert set(df_json["run_id"].unique()) == {run_id}
    assert len(df_csv) == len(df_json) == 18

    for ds_key in DATASETS:
        for mk in MODELS:
            b = load_model_bundle(ds_key, mk)
            assert b["run_id"] == run_id


def test_streamlit_app_smoke_3_tabs() -> None:
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(SRC_ROOT / "ung_dung" / "app_streamlit.py"), default_timeout=20)
    at.run()
    assert not at.exception
    assert len(at.tabs) == 3

    # Kiểm tra bật checkbox Hội chẩn không gây exception
    if at.checkbox:
        at.checkbox[0].set_value(True).run()
        assert not at.exception
