"""Tầng dịch vụ nạp mô hình, xử lý hội thoại, thực nghiệm và dự đoán hàng loạt (100% Offline)."""

from __future__ import annotations

import json
import sys
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

SRC_DIR = Path(__file__).resolve().parents[1]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ung_dung.bo_nap_tai_nguyen import (  # noqa: E402
    get_bundle_scope,
    list_available_models,
    load_chat_history,
    load_dataset_stats,
    load_experiment_metrics,
    load_model_bundle,
    load_sample_test_rows,
    save_chat_history,
)
from ung_dung.bo_tra_loi_chatbot import (  # noqa: E402
    QUICK_SYMPTOMS_VI,
    build_clarifying_questions,
    build_clarifying_question_specs,
    build_suggested_symptoms,
    create_empty_dialogue_state,
    format_chatbot_reply,
    get_disease_description,
    get_disease_display_name,
    predict_batch_dataframe,
    predict_top_k,
    process_conversation_turn,
)
from ung_dung.cau_hinh import (  # noqa: E402
    ALL_MODELS_DISPLAY,
    DATASETS,
    MODELS,
    RESULT_DIR,
    SAMPLE_QUESTIONS,
    SHORT_MEDICAL_ADVICE,
)

# Bộ nhớ trạng thái hội thoại theo session_id trên máy cục bộ
_DIALOGUE_SESSIONS: Dict[str, Dict[str, Any]] = {}


@lru_cache(maxsize=20)
def get_cached_bundle(dataset_key: str, model_key: str) -> Optional[Dict[str, Any]]:
    """Nạp và cache bundle mô hình từ 03_mo_hinh/ (không train lại)."""
    if dataset_key not in DATASETS or model_key not in MODELS:
        return None
    return load_model_bundle(dataset_key, model_key)


def get_dialogue_state(session_id: str) -> Dict[str, Any]:
    """Lấy hoặc khởi tạo trạng thái hội thoại đa lượt theo session_id."""
    if session_id not in _DIALOGUE_SESSIONS:
        _DIALOGUE_SESSIONS[session_id] = create_empty_dialogue_state()
    return _DIALOGUE_SESSIONS[session_id]


def reset_dialogue_state(session_id: str) -> Dict[str, Any]:
    """Đặt lại trạng thái ca bệnh hiện tại (Ca mới)."""
    _DIALOGUE_SESSIONS[session_id] = create_empty_dialogue_state()
    return _DIALOGUE_SESSIONS[session_id]


def resolve_ensemble_bundles(
    dataset_key: str,
) -> Tuple[Optional[List[Tuple[Dict[str, Any], float]]], Optional[str], Optional[str]]:
    """Đọc trọng số Ensemble chọn trên Validation và nạp các bundle tương ứng."""
    ens_path = RESULT_DIR / "ket_qua_ensemble_doi_chung.json"
    if not ens_path.exists():
        return None, None, "Không tìm thấy tệp `ket_qua_ensemble_doi_chung.json` trong `09_ket_qua/`."

    try:
        with open(ens_path, "r", encoding="utf-8") as f:
            rows = json.load(f)
    except Exception as exc:
        return None, None, f"Lỗi đọc cấu hình Ensemble: {exc}"

    target_row = next(
        (
            r
            for r in rows
            if r.get("dataset") == dataset_key and isinstance(r.get("weights_selected_on_val"), dict)
        ),
        None,
    )
    if target_row is None:
        return None, None, "Không có cấu hình trọng số Ensemble hợp lệ cho bộ dữ liệu này."

    positive_items = [
        (mk, float(w))
        for mk, w in target_row["weights_selected_on_val"].items()
        if float(w) > 0.0
    ]
    if not positive_items:
        return None, None, "Cấu hình Ensemble không có mô hình nào có trọng số dương."

    ens_run_id = target_row.get("run_id")
    available = list_available_models().get(dataset_key, [])
    loaded: List[Tuple[Dict[str, Any], float]] = []
    for mk, w in positive_items:
        if mk not in available:
            return None, None, f"Thiếu tệp mô hình `{mk}` cho Ensemble."
        b = get_cached_bundle(dataset_key, mk)
        if b is None:
            return None, None, f"Không nạp được mô hình `{mk}` cho Ensemble."
        if ens_run_id and b.get("run_id") != ens_run_id:
            return None, None, f"Mô hình `{mk}` lệch `run_id` với kết quả Ensemble."
        loaded.append((b, w))

    desc = ", ".join(f"{MODELS.get(b['model_key'], b['model_key'])} ({w:.2f})" for b, w in loaded)
    return loaded, f"Hội chẩn theo Validation: {desc}", None


def _serialize_structured_result(
    result: Dict[str, Any],
    dataset_key: str,
    model_key: str,
) -> Dict[str, Any]:
    """Chuẩn hóa kết quả từ bo_tra_loi_chatbot thành payload JSON sạch cho frontend."""
    preds_out: List[Dict[str, Any]] = []
    for item in result.get("predictions", []):
        en_name = item["disease"]
        preds_out.append(
            {
                "disease_en": en_name,
                "disease_vi": get_disease_display_name(en_name),
                "description_vi": get_disease_description(en_name),
                "confidence": item.get("confidence"),
            }
        )

    active_models = result.get("active_models", [])
    effective_md = MODELS.get(model_key, model_key)
    if model_key == "ensemble_top3":
        effective_md = " + ".join(MODELS.get(key, key) for key in active_models) or "Hội chẩn"
    return {
        "status": result.get("status", "ok"),
        "reason": result.get("reason", ""),
        "dataset_key": dataset_key,
        "dataset_name": DATASETS.get(dataset_key, {}).get("ten_ngan", dataset_key),
        "model_key": model_key,
        "model_name": effective_md,
        "active_models": active_models,
        "predictions": preds_out,
        "vi_matches": result.get("vi_matches", []),
        "matched_tabular_features": result.get("matched_tabular_features", []),
        "unsupported_features": result.get("unsupported_features", []),
        "past_resolved_symptoms": result.get("past_resolved_symptoms", []),
        "nmt_english_text": result.get("nmt_english_text"),
        "inference_ms": round(float(result.get("inference_ms", 0.0)), 2),
        "red_flag_detected": bool(result.get("red_flag_detected")),
        "is_treatment_request": bool(result.get("is_treatment_request")),
        "low_confidence_warning": bool(result.get("low_confidence_warning")),
        "confidence_level": result.get("confidence_level"),
        "score_details": result.get("score_details"),
        "no_feature_matched": bool(result.get("no_feature_matched")),
        "clarifying_questions": build_clarifying_questions(result),
        "suggested_symptoms": build_suggested_symptoms(result),
        **({"clarification_items": build_clarifying_question_specs(result)}
           if result.get("reason") == "tabular_needs_clarification" else {}),
        "disclaimer": SHORT_MEDICAL_ADVICE,
    }


def serialize_dialogue_state(state: Dict[str, Any]) -> Dict[str, Any]:
    """Trích thông tin tóm tắt ca hiện tại để hiển thị ở panel bên phải."""
    return {
        "active": bool(state.get("active")),
        "turn_count": int(state.get("turn_count", 0)),
        "subject_role": state.get("subject_role") or "self",
        "current_clauses": list(state.get("current_clauses", [])),
        "negated_clauses": list(state.get("negated_clauses", [])),
        "uncertain_clauses": list(state.get("uncertain_clauses", [])),
        "dataset_key": state.get("dataset_key"),
        "model_key": state.get("model_key"),
    }


def handle_chat_turn(
    message: str,
    dataset_key: str,
    model_key: str,
    use_ensemble: bool = False,
    session_id: str = "default",
) -> Dict[str, Any]:
    """Chạy 1 lượt tư vấn hội thoại và lưu lịch sử."""
    clean_msg = (message or "").strip()
    if not clean_msg:
        raise ValueError("Nội dung mô tả triệu chứng không được để trống.")
    if dataset_key not in DATASETS:
        raise ValueError(f"Bộ dữ liệu không hợp lệ: {dataset_key}")
    if model_key not in MODELS:
        raise ValueError(f"Mô hình không hợp lệ: {model_key}")

    bundle = get_cached_bundle(dataset_key, model_key)
    ensemble_bundles = None
    effective_model_key = model_key
    ensemble_note = None

    if use_ensemble:
        ensemble_bundles, ensemble_note, ens_err = resolve_ensemble_bundles(dataset_key)
        if ens_err:
            raise ValueError(ens_err)
        effective_model_key = "ensemble_top3"

    if bundle is None and not ensemble_bundles:
        raise FileNotFoundError(
            f"Chưa tìm thấy mô hình {MODELS[model_key]} cho bộ {DATASETS[dataset_key]['ten_ngan']} trong 03_mo_hinh/."
        )

    history = load_chat_history()
    now_iso = datetime.now().isoformat(timespec="seconds")
    user_entry = {
        "timestamp": now_iso,
        "role": "user",
        "content": clean_msg,
        "dataset": dataset_key,
        "model": effective_model_key,
    }
    history.append(user_entry)

    state = get_dialogue_state(session_id)
    new_state, raw_result = process_conversation_turn(
        state,
        clean_msg,
        bundle if bundle is not None else ensemble_bundles[0][0],
        dataset_key,
        effective_model_key,
        ensemble_bundles=ensemble_bundles,
        top_k=3,
    )
    _DIALOGUE_SESSIONS[session_id] = new_state

    reply_text = format_chatbot_reply(raw_result, dataset_key, effective_model_key)
    structured = _serialize_structured_result(raw_result, dataset_key, effective_model_key)
    assistant_entry = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "role": "assistant",
        "content": reply_text,
        "dataset": dataset_key,
        "model": effective_model_key,
        "structured_result": raw_result,
    }
    history.append(assistant_entry)
    save_chat_history(history)

    return {
        "user_message": {
            "timestamp": user_entry["timestamp"],
            "role": "user",
            "content": clean_msg,
        },
        "assistant_message": {
            "timestamp": assistant_entry["timestamp"],
            "role": "assistant",
            "content": reply_text,
            "structured": structured,
        },
        "ensemble_note": ensemble_note,
        "dialogue_state": serialize_dialogue_state(new_state),
    }


def get_formatted_history() -> List[Dict[str, Any]]:
    """Đọc lịch sử đã lưu và chuẩn hóa cấu trúc cho frontend Web Local."""
    out: List[Dict[str, Any]] = []
    for item in load_chat_history():
        role = item.get("role", "assistant")
        entry: Dict[str, Any] = {
            "timestamp": item.get("timestamp", ""),
            "role": role,
            "content": item.get("content", ""),
            "dataset": item.get("dataset", ""),
            "model": item.get("model", ""),
        }
        raw_res = item.get("structured_result")
        if role == "assistant" and isinstance(raw_res, dict):
            entry["structured"] = _serialize_structured_result(
                raw_res,
                item.get("dataset", "symptom2disease"),
                item.get("model", "naive_bayes"),
            )
        out.append(entry)
    return out


def get_experiments_payload() -> Dict[str, Any]:
    """Tổng hợp số liệu thật từ 09_ket_qua/ cho bảng điều khiển thực nghiệm."""
    df = load_experiment_metrics()
    metrics_rows: List[Dict[str, Any]] = []
    if df is not None and not df.empty:
        max_by_ds = df[df["model"] != "dummy_baseline"].groupby("dataset")["test_macro_f1"].transform("max")
        df_clean = df.copy()
        df_clean["is_best"] = (
            (df_clean["model"] != "dummy_baseline")
            & (df_clean["test_macro_f1"] >= max_by_ds.reindex(df_clean.index, fill_value=999) - 1e-9)
        )
        for row in df_clean.to_dict(orient="records"):
            row["dataset_name"] = DATASETS.get(row["dataset"], {}).get("ten_ngan", row["dataset"])
            row["model_name"] = ALL_MODELS_DISPLAY.get(row["model"], row["model"])
            metrics_rows.append(row)

    stats_rows = load_dataset_stats() or []
    for s in stats_rows:
        s["dataset_name"] = DATASETS.get(s["dataset"], {}).get("ten_ngan", s["dataset"])

    ens_rows: List[Dict[str, Any]] = []
    ens_path = RESULT_DIR / "ket_qua_ensemble_doi_chung.json"
    if ens_path.exists():
        with open(ens_path, "r", encoding="utf-8") as f:
            ens_rows = json.load(f)
        for er in ens_rows:
            er["dataset_name"] = DATASETS.get(er.get("dataset", ""), {}).get("ten_ngan", er.get("dataset", ""))

    cm_available: Dict[str, List[str]] = {}
    cm_dir = RESULT_DIR / "confusion_matrix"
    if cm_dir.exists():
        for ds_k in DATASETS:
            cm_available[ds_k] = [
                mk for mk in MODELS if (cm_dir / f"{ds_k}_{mk}.png").exists()
            ]

    rel_available = [
        ds_k for ds_k in DATASETS if (RESULT_DIR / f"reliability_{ds_k}.png").exists()
    ]

    return {
        "metrics": metrics_rows,
        "dataset_stats": stats_rows,
        "ensemble_comparison": ens_rows,
        "confusion_matrices": cm_available,
        "reliability_plots": rel_available,
    }


def predict_batch_lines(
    dataset_key: str,
    model_key: str,
    lines: List[str],
) -> Dict[str, Any]:
    """Dự đoán hàng loạt danh sách câu mô tả triệu chứng."""
    bundle = get_cached_bundle(dataset_key, model_key)
    if bundle is None:
        raise FileNotFoundError("Chưa có tệp mô hình cho tổ hợp đã chọn.")

    clean_lines = [ln.strip() for ln in lines if ln and ln.strip()]
    if not clean_lines:
        raise ValueError("Chưa có dòng mô tả triệu chứng hợp lệ nào.")

    rows: List[Dict[str, Any]] = []
    for idx, line in enumerate(clean_lines, start=1):
        res = predict_top_k(bundle, line, top_k=1)
        if res["status"] == "ok" and res["predictions"]:
            top1 = res["predictions"][0]
            benh = get_disease_display_name(top1["disease"])
            conf = top1["confidence"]
        else:
            benh = ""
            conf = None
        rows.append(
            {
                "stt": idx,
                "mo_ta_trieu_chung": line,
                "trang_thai": res["status"],
                "ly_do": res["reason"],
                "trieu_chung_anh_xa": ", ".join(res["vi_matches"]),
                "benh_du_doan": benh,
                "diem_du_doan_pct": conf,
            }
        )

    ok_count = sum(1 for r in rows if r["trang_thai"] == "ok")
    return {
        "dataset_key": dataset_key,
        "dataset_name": DATASETS[dataset_key]["ten_ngan"],
        "model_key": model_key,
        "model_name": MODELS[model_key],
        "total": len(rows),
        "ok_count": ok_count,
        "rejected_count": len(rows) - ok_count,
        "rows": rows,
    }


def predict_batch_csv_dataframe(
    dataset_key: str,
    model_key: str,
    df_input: pd.DataFrame,
) -> Dict[str, Any]:
    """Dự đoán hàng loạt từ DataFrame CSV đã nạp."""
    bundle = get_cached_bundle(dataset_key, model_key)
    if bundle is None:
        raise FileNotFoundError("Chưa có tệp mô hình cho tổ hợp đã chọn.")
    if df_input.empty:
        raise ValueError("Tệp CSV tải lên không có dòng dữ liệu nào.")

    df_out = predict_batch_dataframe(bundle, df_input)
    if "predicted_disease" in df_out.columns:
        df_out["benh_du_doan"] = df_out["predicted_disease"]

    # Chuyển NaN thành None để FastAPI trả JSON hợp lệ
    records = json.loads(df_out.to_json(orient="records", force_ascii=False))
    ok_count = sum(1 for r in records if r.get("status") == "ok")
    return {
        "dataset_key": dataset_key,
        "dataset_name": DATASETS[dataset_key]["ten_ngan"],
        "model_key": model_key,
        "model_name": MODELS[model_key],
        "total": len(records),
        "ok_count": ok_count,
        "rejected_count": len(records) - ok_count,
        "columns": list(df_out.columns),
        "rows": records,
    }


def get_initial_config_payload() -> Dict[str, Any]:
    """Thông tin cấu hình khởi tạo ứng dụng Web Local."""
    available = list_available_models()
    datasets_meta = {}
    for k, v in DATASETS.items():
        bundle_sample = None
        if available.get(k):
            bundle_sample = get_cached_bundle(k, available[k][0])
        scope = get_bundle_scope(bundle_sample)
        name = v["ten_hien_thi"]
        if scope.get("num_classes"):
            name += f" · {scope['num_classes']} bệnh"
        datasets_meta[k] = {**v, "ten_hien_thi": name, "feature_count": 0, **scope}

    return {
        "datasets": datasets_meta,
        "models": MODELS,
        "all_models_display": ALL_MODELS_DISPLAY,
        "available_models": available,
        "sample_questions": SAMPLE_QUESTIONS,
        "quick_symptoms": QUICK_SYMPTOMS_VI,
        "disclaimer": SHORT_MEDICAL_ADVICE,
    }


def get_sample_csv_bytes(dataset_key: str) -> Optional[bytes]:
    if dataset_key not in DATASETS:
        return None
    df = load_sample_test_rows(dataset_key, n=5)
    if df is None:
        return None
    return df.to_csv(index=False).encode("utf-8")
