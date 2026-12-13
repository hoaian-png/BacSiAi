"""
Đánh giá ĐẠT/TRƯỢT độc lập trên tập V3 (8 câu mới, không dùng để tuning parser) trên đủ 15 tổ hợp (3 datasets × 5 models).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Set

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "01_ma_nguon" / "Code"))

from danh_gia.danh_gia_chatbot_tieng_viet import compute_extraction_prf
from ung_dung.bo_nap_tai_nguyen import load_model_bundle
from ung_dung.bo_tra_loi_chatbot import extract_canonical_symptom_ids, predict_top_k

V3_PATH = ROOT / "02_du_lieu" / "03_du_lieu_app" / "tap_nghiem_thu_doc_lap_v3.json"
OUT_PATH = ROOT / "09_ket_qua" / "ket_qua_nghiem_thu_doc_lap_v3.json"
DATASETS = ["symptom2disease", "symptom_to_diagnosis", "disease_symptom_extensive"]
MODELS = ["naive_bayes", "logistic_regression", "linear_svc", "random_forest", "xgboost"]


def _id_matches(target: str, extracted_ids: List[str]) -> bool:
    t = " ".join(target.lower().split())
    for item in extracted_ids:
        it = " ".join(item.lower().split())
        if t == it or f" {t} " in f" {it} ":
            return True
    return False


def test_independent_acceptance_v3_all_15_models() -> None:
    with open(V3_PATH, "r", encoding="utf-8") as f:
        cases: List[Dict[str, Any]] = json.load(f)

    bundles = {(ds, mk): load_model_bundle(ds, mk) for ds in DATASETS for mk in MODELS}
    extraction_records: List[Dict[str, Set[str]]] = []
    status_total, status_ok = 0, 0
    flag_total, flag_ok = 0, 0
    cls_total, cls_top1, cls_top3 = 0, 0, 0

    for c in cases:
        q = c["query"]
        extracted = extract_canonical_symptom_ids(q)
        if not c["expected_flags"].get("is_general_info_query", False):
            extraction_records.append({"expected": set(c["expected_present"]), "predicted": set(extracted)})
            for req in c["expected_present"]:
                assert _id_matches(req, extracted), f"[{c['id']}] Thiếu '{req}' trong {extracted}"
        for ban in c["expected_absent"]:
            assert not _id_matches(ban, extracted), f"[{c['id']}] Có '{ban}' bị cấm trong {extracted}"

        for ds in DATASETS:
            for mk in MODELS:
                res = predict_top_k(bundles[(ds, mk)], q, top_k=3)
                status_total += 1
                exp_status = c["expected_status_by_dataset"][ds]
                if ds == "disease_symptom_extensive" and c["category"] == "zero_train_only":
                    from ung_dung.bo_tra_loi_chatbot import get_tabular_supported_features
                    supported = get_tabular_supported_features(bundles[(ds, mk)])
                    exp_status = "ok" if supported.intersection(c["expected_present"]) else "rejected"
                assert res["status"] == exp_status, (
                    f"[{c['id']}][{ds}/{mk}] status={res['status']} != {exp_status}"
                )
                status_ok += 1

                for fk, fv in c["expected_flags"].items():
                    flag_total += 1
                    assert res.get(fk) == fv, f"[{c['id']}][{ds}/{mk}] {fk}={res.get(fk)} != {fv}"
                    flag_ok += 1

                gt_map = c.get("qa_ground_truth_disease") or {}
                if ds in gt_map and res["status"] == "ok":
                    gt = str(gt_map[ds]).lower()
                    preds = [p["disease"].lower() for p in res["predictions"]]
                    cls_total += 1
                    if preds and preds[0] == gt:
                        cls_top1 += 1
                    if gt in preds[:3]:
                        cls_top3 += 1

    prf = compute_extraction_prf(extraction_records)
    summary = {
        "n_unique_queries": len(cases),
        "n_query_dataset_pairs": len(cases) * len(DATASETS),
        "n_query_dataset_model_runs": status_total,
        "models_evaluated": MODELS,
        "n_models_evaluated": len(MODELS),
        "label_type": "nhãn QA kỹ thuật nội bộ (chưa thẩm định lâm sàng)",
        "extraction_prf": prf,
        "status_accuracy": round(status_ok / max(1, status_total), 4),
        "flag_accuracy": round(flag_ok / max(1, flag_total), 4),
        "qa_classification": {
            "n_unique_queries_with_qa_label": sum(1 for c in cases if c.get("qa_ground_truth_disease")),
            "n_query_dataset_model_runs_evaluated": cls_total,
            "top1_accuracy": round(cls_top1 / max(1, cls_total), 4),
            "top3_accuracy": round(cls_top3 / max(1, cls_total), 4),
        },
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    assert prf["recall"] == 1.0
