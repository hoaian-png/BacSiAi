"""
Đánh giá end-to-end Chatbot tiếng Việt trên tập kiểm thử độc lập (QA kỹ thuật):
- Ground truth và dự đoán dùng chung tập symptom ID chuẩn hóa (canonical tokens).
- Tính TP, FP, FN trên tất cả các câu (có triệu chứng, phủ định và không triệu chứng).
- Đo Top-1 Accuracy, Macro F1, Top-3 Accuracy và tỷ lệ từ chối.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Set

from sklearn.metrics import accuracy_score, f1_score

BASE_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(BASE_DIR / "01_ma_nguon" / "Code"))

from ung_dung.bo_nap_tai_nguyen import load_model_bundle
from ung_dung.bo_tra_loi_chatbot import extract_canonical_symptom_ids, predict_top_k

QA_PATH = BASE_DIR / "02_du_lieu" / "03_du_lieu_app" / "tap_kiem_thu_tieng_viet.json"
OUT_PATH = BASE_DIR / "09_ket_qua" / "ket_qua_chatbot_tieng_viet.json"


def _normalize_symptom_tokens(symptoms: Set[str] | List[str]) -> Set[str]:
    """Chuẩn hóa cụm triệu chứng thành tập symptom ID chuẩn để đối chiếu 1-1 không dùng substring."""
    out: Set[str] = set()
    for s in symptoms:
        s_clean = " ".join(str(s).lower().strip().split())
        if s_clean:
            out.add(s_clean)
    return out


def _tokens_match(expected_id: str, predicted_ids: Set[str]) -> bool:
    if expected_id in predicted_ids:
        return True
    return any(expected_id == p or f" {expected_id} " in f" {p} " for p in predicted_ids)


def compute_extraction_prf(records: List[Dict[str, Set[str]]]) -> Dict[str, Any]:
    """
    Tính TP, FP, FN, Precision, Recall, F1 trên tập các bản ghi {expected: set, predicted: set}.
    Mọi triệu chứng dự đoán thừa trên bất kỳ câu nào đều tính vào FP.
    """
    tp, fp, fn = 0, 0, 0
    for rec in records:
        exp_set = _normalize_symptom_tokens(rec.get("expected", set()))
        pred_set = _normalize_symptom_tokens(rec.get("predicted", set()))

        matched_preds: Set[str] = set()
        for e in exp_set:
            hit = None
            for p in pred_set:
                if p == e or f" {e} " in f" {p} ":
                    hit = p
                    break
            if hit is not None:
                tp += 1
                matched_preds.add(hit)
            else:
                fn += 1
        fp += len(pred_set - matched_preds)

    prec = tp / max(1, tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / max(1, tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * prec * rec) / max(1e-9, prec + rec) if (prec + rec) > 0 else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
    }


def evaluate_vietnamese_qa(dataset_key: str = "symptom2disease", model_key: str = "logistic_regression") -> Dict[str, Any]:
    with open(QA_PATH, "r", encoding="utf-8") as f:
        payload = json.load(f)

    cases = payload["cases"]
    bundle = load_model_bundle(dataset_key, model_key)
    if bundle is None:
        raise RuntimeError(f"Không tìm thấy bundle {dataset_key}/{model_key}")

    extraction_records: List[Dict[str, Set[str]]] = []
    negation_violations = 0

    for c in cases:
        pred_ids = set(extract_canonical_symptom_ids(c["text"]))
        for f_sym in c.get("forbidden_symptoms", []):
            if _tokens_match(f_sym.lower(), pred_ids):
                negation_violations += 1
        # Chỉ tính extraction PRF trên các câu có gán ground truth triệu chứng hoặc câu không triệu chứng/phủ định
        if c.get("expected_symptoms") or c["category"] in ("khong_trieu_chung", "phu_dinh"):
            extraction_records.append(
                {
                    "expected": set(c.get("expected_symptoms", [])),
                    "predicted": pred_ids,
                }
            )

    ext_metrics = compute_extraction_prf(extraction_records)
    ext_metrics["negation_violations"] = negation_violations

    y_true, y_pred, top3_hits = [], [], []
    per_case_details: List[Dict[str, Any]] = []
    reject_total, reject_hit = 0, 0
    false_reject_valid = 0
    valid_total = 0

    for c in cases:
        res = predict_top_k(bundle, c["text"], top_k=3)
        preds = [p["disease"].lower() for p in res["predictions"]]
        rejected = res["status"] == "rejected"

        if c.get("should_reject"):
            reject_total += 1
            if rejected:
                reject_hit += 1
        elif c.get("in_scope"):
            valid_total += 1
            if rejected:
                false_reject_valid += 1

        exp_d = c.get("expected_disease")
        if exp_d:
            y_true.append(exp_d.lower())
            top1_d = preds[0] if (preds and not rejected) else "__rejected__"
            y_pred.append(top1_d)
            top3_hits.append(1 if (not rejected and exp_d.lower() in preds) else 0)

        per_case_details.append(
            {
                "id": c["id"],
                "category": c["category"],
                "status": res["status"],
                "reason": res["reason"],
                "expected_disease": exp_d,
                "predicted_top3": res["predictions"],
            }
        )

    e2e_acc = float(accuracy_score(y_true, y_pred)) if y_true else 0.0
    e2e_macro_f1 = float(f1_score(y_true, y_pred, average="macro", zero_division=0)) if y_true else 0.0
    e2e_top3 = sum(top3_hits) / max(1, len(top3_hits))
    rejection_rate = reject_hit / max(1, reject_total)
    false_rejection_rate = false_reject_valid / max(1, valid_total)

    report = {
        "metadata": payload["metadata"],
        "evaluated_on": {"dataset": dataset_key, "model": model_key, "run_id": bundle.get("run_id", "unknown")},
        "extraction_metrics": ext_metrics,
        "end_to_end_metrics": {
            "num_labeled_cases": len(y_true),
            "top1_accuracy": round(e2e_acc, 4),
            "macro_f1": round(e2e_macro_f1, 4),
            "top3_accuracy": round(e2e_top3, 4),
        },
        "rejection_metrics": {
            "num_out_of_scope_or_empty": reject_total,
            "rejected_count": reject_hit,
            "rejection_rate": round(rejection_rate, 4),
            "valid_cases": valid_total,
            "false_rejections_on_valid": false_reject_valid,
            "false_rejection_rate": round(false_rejection_rate, 4),
        },
        "details": per_case_details,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


if __name__ == "__main__":
    r = evaluate_vietnamese_qa()
    print(json.dumps({k: v for k, v in r.items() if k != "details"}, ensure_ascii=False, indent=2))
