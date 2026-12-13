"""
Bộ kiểm thử tái hiện các phát hiện từ báo cáo tái kiểm tra 2026-12-03.
Không dùng skip hoặc xfail.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "01_ma_nguon" / "Code"))

from ung_dung.bo_nap_tai_nguyen import load_model_bundle
from ung_dung.bo_tra_loi_chatbot import (
    predict_batch_dataframe,
    predict_ensemble_top_k,
    predict_top_k,
    text_to_tabular_vector,
)


@pytest.fixture(scope="module")
def tabular_lr():
    return load_model_bundle("disease_symptom_extensive", "logistic_regression")


@pytest.mark.parametrize(
    "text,must_have,must_not_have",
    [
        ("Tôi không chỉ sốt mà còn ho", {"fever", "cough"}, set()),
        ("Tôi không bị sốt, ho hay khó thở", set(), {"fever", "cough", "shortness of breath"}),
        ("Tôi không ho và tôi bị sốt cao", {"fever"}, {"cough"}),
        ("I am not only coughing but also have fever", {"cough", "fever"}, set()),
        ("no cough and no fever", set(), {"cough", "fever"}),
        ("đã hết sốt nhưng vẫn ho và đau đầu", {"cough", "headache"}, {"fever"}),
    ],
)
def test_negation_six_mandatory_cases(text: str, must_have: set, must_not_have: set, tabular_lr) -> None:
    _, matched = text_to_tabular_vector(text, tabular_lr["feature_cols"])
    matched_set = set(matched)
    assert must_have.issubset(matched_set), f"{text!r} -> {matched_set}"
    assert not must_not_have.intersection(matched_set), f"{text!r} -> {matched_set}"


@pytest.mark.parametrize("text", ["hello", "Tôi không ho, không sốt"])
def test_unified_rejection_chat_and_batch(text: str) -> None:
    bundle = load_model_bundle("symptom2disease", "logistic_regression")
    res_chat = predict_top_k(bundle, text)
    assert res_chat["status"] == "rejected"
    assert res_chat["predictions"] == []

    df_batch = predict_batch_dataframe(bundle, pd.DataFrame({"text": [text]}))
    assert df_batch.iloc[0]["status"] == "rejected"
    assert df_batch.iloc[0]["predicted_disease"] == ""


def test_batch_mixed_valid_and_rejected_preserves_order() -> None:
    bundle = load_model_bundle("symptom2disease", "logistic_regression")
    df_in = pd.DataFrame(
        {
            "text": [
                "Tôi bị sốt cao, đau hốc mắt và phát ban đỏ.",
                "hello",
                "Tôi không ho, không sốt",
                "Tôi bị ợ nóng, trào ngược và đau thượng vị.",
            ]
        }
    )
    df_out = predict_batch_dataframe(bundle, df_in, allow_partial_rejection=True)
    assert len(df_out) == 4
    assert list(df_out["status"]) == ["ok", "rejected", "rejected", "ok"]
    assert df_out.iloc[1]["predicted_disease"] == ""
    assert df_out.iloc[2]["predicted_disease"] == ""
    assert df_out.iloc[0]["predicted_disease"] != ""
    assert df_out.iloc[3]["predicted_disease"] != ""


def test_ensemble_single_positive_weight_and_validation() -> None:
    b_lr = load_model_bundle("symptom2disease", "logistic_regression")
    b_svc = load_model_bundle("symptom2disease", "linear_svc")
    b_nb = load_model_bundle("symptom2disease", "naive_bayes")

    q = "Tôi bị sốt cao, đau đầu, phát ban đỏ."
    # Chỉ 1 trọng số dương -> phải chạy đúng linear_svc và báo degraded_to_single_model=True
    res_single_w = predict_ensemble_top_k(
        [(b_lr, 0.0), (b_svc, 1.0), (b_nb, 0.0)],
        q,
        top_k=3,
    )
    res_svc = predict_top_k(b_svc, q, top_k=3)
    assert res_single_w["degraded_to_single_model"] is True
    assert res_single_w["active_models"] == ["linear_svc"]
    assert res_single_w["predictions"] == res_svc["predictions"]

    # Nhiều trọng số dương -> khớp xác suất tái tính
    res_multi = predict_ensemble_top_k([(b_lr, 0.5), (b_svc, 0.5)], q, top_k=3)
    assert res_multi["degraded_to_single_model"] is False
    assert set(res_multi["active_models"]) == {"logistic_regression", "linear_svc"}

    # Trọng số sai (tổng != 1 hoặc âm) -> phải raise ValueError
    with pytest.raises(ValueError):
        predict_ensemble_top_k([(b_lr, 0.5), (b_svc, 0.2)], q)
    with pytest.raises(ValueError):
        predict_ensemble_top_k([(b_lr, -0.5), (b_svc, 1.5)], q)

    # Khác run_id hoặc thiếu model -> phải raise ValueError
    b_fake = dict(b_svc)
    b_fake["run_id"] = "run_mismatch"
    with pytest.raises(ValueError):
        predict_ensemble_top_k([(b_lr, 0.5), (b_fake, 0.5)], q)


def test_extraction_evaluator_known_cases_and_mutation() -> None:
    from danh_gia.danh_gia_chatbot_tieng_viet import compute_extraction_prf

    # Đúng hoàn toàn
    m_perfect = compute_extraction_prf([{"expected": {"fever", "cough"}, "predicted": {"fever", "cough"}}])
    assert m_perfect["precision"] == 1.0 and m_perfect["recall"] == 1.0

    # Nhận thừa -> FP tăng, Precision giảm
    m_fp = compute_extraction_prf([{"expected": {"fever"}, "predicted": {"fever", "cough"}}])
    assert m_fp["fp"] == 1 and m_fp["precision"] == 0.5 and m_fp["recall"] == 1.0

    # Bỏ sót -> FN tăng, Recall giảm
    m_fn = compute_extraction_prf([{"expected": {"fever", "cough"}, "predicted": {"fever"}}])
    assert m_fn["fn"] == 1 and m_fn["precision"] == 1.0 and m_fn["recall"] == 0.5

    # Sai hoàn toàn
    m_zero = compute_extraction_prf([{"expected": {"fever"}, "predicted": {"cough"}}])
    assert m_zero["precision"] == 0.0 and m_zero["recall"] == 0.0

    # Tập rỗng / phủ định sạch
    m_empty = compute_extraction_prf([{"expected": set(), "predicted": set()}])
    assert m_empty["tp"] == 0 and m_empty["fp"] == 0 and m_empty["fn"] == 0

    # Mutation check: chèn thêm 1 triệu chứng sai vào câu có triệu chứng phải tăng FP và giảm Precision
    base_cases = [{"expected": {"high fever", "skin rash"}, "predicted": {"high fever", "skin rash"}}]
    mutated_cases = [{"expected": {"high fever", "skin rash"}, "predicted": {"high fever", "skin rash", "cough"}}]
    m_base = compute_extraction_prf(base_cases)
    m_mut = compute_extraction_prf(mutated_cases)
    assert m_mut["fp"] > m_base["fp"]
    assert m_mut["precision"] < m_base["precision"]


def test_partial_dataset_run_preserves_main_artifacts_and_failure_safety(tmp_path: Path, monkeypatch) -> None:
    import huan_luyen.train_15_to_hop as tr

    fake_model_dir = tmp_path / "03_mo_hinh"
    fake_res_dir = tmp_path / "09_ket_qua"
    fake_cm_dir = fake_res_dir / "confusion_matrix"
    fake_detail_dir = fake_res_dir / "chi_tiet_tung_to_hop"
    for d in (fake_model_dir, fake_res_dir, fake_cm_dir, fake_detail_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Tạo bảng chính thức giả lập đủ 18 dòng
    orig_rows = [{"dataset": f"ds_{i//6}", "model": f"m_{i%6}", "run_id": "run_orig"} for i in range(18)]
    (fake_res_dir / "ket_qua_15_to_hop.json").write_text(json.dumps(orig_rows), encoding="utf-8")
    pd.DataFrame(orig_rows).to_csv(fake_res_dir / "ket_qua_15_to_hop.csv", index=False)

    monkeypatch.setattr(tr, "MODEL_DIR", fake_model_dir)
    monkeypatch.setattr(tr, "RESULT_DIR", fake_res_dir)
    monkeypatch.setattr(tr, "CM_DIR", fake_cm_dir)
    monkeypatch.setattr(tr, "DETAIL_DIR", fake_detail_dir)
    monkeypatch.setattr(sys, "argv", ["train_15_to_hop.py", "--dataset", "symptom_to_diagnosis"])

    # Giả lập chạy thành công 1 dataset -> bảng 18 dòng chính thức phải còn nguyên, kết quả riêng nằm ở runs/
    tr.main()
    after_df = pd.read_csv(fake_res_dir / "ket_qua_15_to_hop.csv")
    assert len(after_df) == 18
    assert set(after_df["run_id"]) == {"run_orig"}
    runs_dirs = list((fake_res_dir / "runs").glob("run_*"))
    assert len(runs_dirs) == 1
    assert (runs_dirs[0] / "ket_qua_15_to_hop.csv").exists()

    # Mô phỏng lỗi giữa chừng khi chạy --dataset all -> bảng chính thức vẫn không bị hỏng
    monkeypatch.setattr(sys, "argv", ["train_15_to_hop.py", "--dataset", "all"])
    def _boom(*args, **kwargs):
        raise RuntimeError("Simulated mid-run crash")
    monkeypatch.setattr(tr, "save_confusion_matrix_plot", _boom)
    with pytest.raises(RuntimeError, match="Simulated mid-run crash"):
        tr.main()
    staged_models = list(fake_model_dir.glob("_staging_*/*/*.joblib"))
    assert len(staged_models) == 1
    after_crash_df = pd.read_csv(fake_res_dir / "ket_qua_15_to_hop.csv")
    assert len(after_crash_df) == 18
    assert set(after_crash_df["run_id"]) == {"run_orig"}
