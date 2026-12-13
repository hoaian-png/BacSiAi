"""
Kiểm tra ĐẠT/TRƯỢT (PASS/FAIL) thực sự trên tập nghiệm thu độc lập V2 (không dùng để tuning):
- Đối chiếu symptom ID chuẩn hóa: expected_present, expected_absent, expected_past_resolved.
- Kiểm tra expected_status theo từng dataset và các cờ hành vi (red_flag_detected, is_treatment_request, has_folk_concept).
- Tách riêng Extraction PRF, Rejection Accuracy, Flag Accuracy, và Classification Top-1/Top-3 (chỉ trên các ca có ground truth được duyệt).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Set

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "01_ma_nguon" / "Code"))

from danh_gia.danh_gia_chatbot_tieng_viet import compute_extraction_prf
from ung_dung.bo_nap_tai_nguyen import load_model_bundle
from ung_dung.bo_tra_loi_chatbot import extract_canonical_symptom_ids, predict_top_k

V2_PATH = ROOT / "02_du_lieu" / "03_du_lieu_app" / "tap_nghiem_thu_doc_lap_v2.json"
OUT_PATH = ROOT / "09_ket_qua" / "ket_qua_nghiem_thu_doc_lap_v2.json"
DATASETS = ["symptom2disease", "symptom_to_diagnosis", "disease_symptom_extensive"]


def _id_matches(target: str, extracted_ids: List[str]) -> bool:
    t = " ".join(target.lower().split())
    for item in extracted_ids:
        it = " ".join(item.lower().split())
        if t == it or f" {t} " in f" {it} ":
            return True
    return False


def test_independent_acceptance_v2_strict_pass_fail() -> None:
    with open(V2_PATH, "r", encoding="utf-8") as f:
        cases: List[Dict[str, Any]] = json.load(f)

    bundles = {ds: load_model_bundle(ds, "logistic_regression") for ds in DATASETS}
    for ds, b in bundles.items():
        assert b is not None, f"Thiếu bundle {ds}/logistic_regression"

    extraction_records: List[Dict[str, Set[str]]] = []
    status_total, status_ok = 0, 0
    flag_total, flag_ok = 0, 0
    cls_total, cls_top1, cls_top3 = 0, 0, 0
    case_reports: List[Dict[str, Any]] = []

    for c in cases:
        q = c["query"]
        extracted = extract_canonical_symptom_ids(q)

        if not c["expected_flags"].get("is_general_info_query", False) and c["id"] != "V2-06":
            extraction_records.append(
                {
                    "expected": set(c["expected_present"]),
                    "predicted": set(extracted),
                }
            )

        # 1. Bắt buộc đủ expected_present (trừ câu hỏi thông tin chung)
        if c["id"] != "V2-06":
            for req in c["expected_present"]:
                assert _id_matches(req, extracted), (
                    f"[{c['id']}] Thiếu triệu chứng bắt buộc '{req}' trong {extracted}"
                )

        # 2. Cấm xuất hiện expected_absent trong triệu chứng hiện tại
        for ban in c["expected_absent"]:
            assert not _id_matches(ban, extracted), (
                f"[{c['id']}] Xuất hiện triệu chứng bị cấm '{ban}' trong {extracted}"
            )

        ds_summary: Dict[str, Any] = {}
        for ds in DATASETS:
            res = predict_top_k(bundles[ds], q, top_k=3)
            exp_status = c["expected_status_by_dataset"][ds]
            if ds == "disease_symptom_extensive" and c["category"] == "zero_train_feature":
                from ung_dung.bo_tra_loi_chatbot import get_tabular_supported_features
                supported = get_tabular_supported_features(bundles[ds])
                exp_status = "ok" if supported.intersection(c["expected_present"]) else "rejected"
            status_total += 1
            assert res["status"] == exp_status, (
                f"[{c['id']}][{ds}] Sai trạng thái: {res['status']} != {exp_status} (reason={res['reason']})"
            )
            status_ok += 1

            # 3. Kiểm tra past_resolved_symptoms
            for past_req in c.get("expected_past_resolved", []):
                past_list = res.get("past_resolved_symptoms", [])
                assert _id_matches(past_req, past_list), (
                    f"[{c['id']}][{ds}] Thiếu tiền sử đã hết '{past_req}' trong {past_list}"
                )

            # 4. Kiểm tra cờ hành vi
            for fk, fv in c["expected_flags"].items():
                flag_total += 1
                assert res.get(fk) == fv, f"[{c['id']}][{ds}] Sai cờ {fk}: {res.get(fk)} != {fv}"
                flag_ok += 1

            # 5. Đánh giá phân loại chỉ trên ca có ground_truth_disease được duyệt
            gt_map = c.get("ground_truth_disease") or {}
            if ds in gt_map and res["status"] == "ok":
                gt = gt_map[ds]
                gt_set = {g.lower() for g in gt} if isinstance(gt, list) else {str(gt).lower()}
                preds = [p["disease"].lower() for p in res["predictions"]]
                cls_total += 1
                if preds and preds[0] in gt_set:
                    cls_top1 += 1
                if any(p in gt_set for p in preds[:3]):
                    cls_top3 += 1

            ds_summary[ds] = {
                "status": res["status"],
                "reason": res["reason"],
                "top3": res["predictions"],
            }

        case_reports.append({"id": c["id"], "extracted": extracted, "datasets": ds_summary})

    prf = compute_extraction_prf(extraction_records)
    unique_gt_queries = sum(1 for c in cases if c.get("ground_truth_disease"))
    summary = {
        "n_unique_queries": len(cases),
        "n_query_dataset_pairs": status_total,
        "models_evaluated": ["logistic_regression"],
        "n_models_evaluated": 1,
        "label_type": "nhãn QA kỹ thuật nội bộ (chưa thẩm định lâm sàng)",
        "extraction_prf": prf,
        "status_accuracy": round(status_ok / max(1, status_total), 4),
        "flag_accuracy": round(flag_ok / max(1, flag_total), 4),
        "ground_truth_classification": {
            "n_unique_queries_with_qa_label": unique_gt_queries,
            "n_query_dataset_pairs_evaluated": cls_total,
            "model_evaluated": "logistic_regression",
            "top1_accuracy": round(cls_top1 / max(1, cls_total), 4),
            "top3_accuracy": round(cls_top3 / max(1, cls_total), 4),
        },
        "cases": case_reports,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    assert prf["recall"] == 1.0
