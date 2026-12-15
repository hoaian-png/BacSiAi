"""Tiện ích nạp mô hình đã train sẵn (03_mo_hinh/), kết quả thực nghiệm (09_ket_qua/) và lịch sử chat."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import pandas as pd

from ung_dung.cau_hinh import (
    APP_DATA_DIR,
    CHAT_HISTORY_PATH,
    DATA_PROC_DIR,
    DATA_STATS_PATH,
    DATASETS,
    METRICS_CSV_PATH,
    MODEL_DIR,
    RESULT_DIR,
)


def load_model_bundle(dataset_key: str, model_key: str) -> Optional[Dict[str, Any]]:
    """Nạp bundle model đã train sẵn từ 03_mo_hinh/. Tuyệt đối không train lại."""
    path = MODEL_DIR / dataset_key / f"{model_key}.joblib"
    if not path.exists():
        return None
    return joblib.load(path)


def list_available_models() -> Dict[str, List[str]]:
    """Liệt kê các model đã có sẵn theo từng dataset."""
    available: Dict[str, List[str]] = {}
    for ds_key in DATASETS:
        ds_dir = MODEL_DIR / ds_key
        if ds_dir.exists():
            available[ds_key] = sorted(p.stem for p in ds_dir.glob("*.joblib"))
        else:
            available[ds_key] = []
    return available


def load_experiment_metrics() -> Optional[pd.DataFrame]:
    json_path = RESULT_DIR / "ket_qua_15_to_hop.json"
    if json_path.exists():
        with open(json_path, "r", encoding="utf-8") as f:
            return pd.DataFrame(json.load(f))
    if not METRICS_CSV_PATH.exists():
        return None
    return pd.read_csv(METRICS_CSV_PATH)


def load_dataset_stats() -> Optional[List[Dict[str, Any]]]:
    if not DATA_STATS_PATH.exists():
        return None
    with open(DATA_STATS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def get_bundle_scope(bundle: dict | None) -> dict:
    if not bundle:
        return {}
    encoder = bundle.get("label_encoder")
    scope = {
        "num_classes": len(encoder.classes_) if encoder is not None else None,
        "feature_count": len(bundle.get("feature_cols") or []),
        "run_id": bundle.get("run_id"),
        "split_run_id": bundle.get("split_run_id"),
    }
    path = RESULT_DIR / "do_tin_cay_20261215" / "pham_vi_bundle.json"
    if path.is_file():
        with path.open(encoding="utf-8") as f:
            entry = json.load(f).get(bundle.get("dataset"), {})
        if all(entry.get(key) == scope[key] for key in ("run_id", "split_run_id")):
            scope["split_rows"] = entry.get("split_rows")
    return scope


def get_confusion_matrix_path(dataset_key: str, model_key: str) -> Optional[Path]:
    p = RESULT_DIR / "confusion_matrix" / f"{dataset_key}_{model_key}.png"
    return p if p.exists() else None


def get_comparison_chart_path() -> Optional[Path]:
    p = RESULT_DIR / "bieu_do_so_sanh_macro_f1.png"
    return p if p.exists() else None


def load_chat_history() -> List[Dict[str, Any]]:
    if not CHAT_HISTORY_PATH.exists():
        return []
    try:
        with open(CHAT_HISTORY_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_chat_history(history: List[Dict[str, Any]]) -> None:
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(CHAT_HISTORY_PATH, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)


def load_sample_test_rows(dataset_key: str, n: int = 5) -> Optional[pd.DataFrame]:
    nhom = DATASETS[dataset_key]["nhom"]
    test_path = DATA_PROC_DIR / nhom / dataset_key / "test.csv"
    if not test_path.exists():
        return None
    return pd.read_csv(test_path).head(n)
