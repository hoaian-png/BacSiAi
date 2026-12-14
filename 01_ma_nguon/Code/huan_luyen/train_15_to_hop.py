"""
Pipeline huấn luyện và đánh giá 15 tổ hợp (3 datasets × 5 models) + DummyClassifier + Ensemble đối chứng.
- Đặt TfidfVectorizer trong Pipeline cho mọi mô hình dùng CalibratedClassifierCV (tránh rò rỉ giữa các fold).
- Chọn siêu tham số và trọng số Ensemble chỉ dựa trên Validation.
- Báo cáo Accuracy, Macro F1, Weighted F1, Top-3 Accuracy, LogLoss, Multiclass Brier Score, ECE (10 uniform bins),
  Bootstrap 95% CI, classification_report theo lớp, reliability diagram, confusion matrix có tên lớp,
  và tách riêng fit_winner_time_s, tuning_total_time_s, batch_infer_ms_per_sample, single_query_e2e_median/p95_ms.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import logging
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import sklearn
import xgboost
from sklearn.calibration import CalibratedClassifierCV
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    log_loss,
    top_k_accuracy_score,
)
from sklearn.naive_bayes import ComplementNB, MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder
from sklearn.svm import LinearSVC
from xgboost import XGBClassifier

RANDOM_STATE = 42
BASE_DIR = Path(__file__).resolve().parents[3]
DATA_PROC_DIR = BASE_DIR / "02_du_lieu" / "02_da_xu_ly"
MODEL_DIR = BASE_DIR / "03_mo_hinh"
RESULT_DIR = BASE_DIR / "09_ket_qua"
CM_DIR = RESULT_DIR / "confusion_matrix"
DETAIL_DIR = RESULT_DIR / "chi_tiet_tung_to_hop"
LOG_DIR = BASE_DIR / "08_nhat_ky_chuong_trinh"

DATASET_SPECS = [
    {"name": "symptom2disease", "group": "nhom_text", "type": "text"},
    {"name": "symptom_to_diagnosis", "group": "nhom_text", "type": "text"},
    {"name": "disease_symptom_extensive", "group": "nhom_tabular", "type": "tabular"},
]


def setup_logger() -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("train_15_to_hop")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    fh = logging.FileHandler(LOG_DIR / "train_15_to_hop.log", encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger


def get_git_status() -> Tuple[str, bool]:
    try:
        commit = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=BASE_DIR, stderr=subprocess.DEVNULL).decode("utf-8").strip()
        dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=BASE_DIR, stderr=subprocess.DEVNULL).decode("utf-8").strip())
        return commit, dirty
    except Exception:
        return "unknown", True


def compute_source_hash() -> str:
    h = hashlib.sha256()
    src_dir = BASE_DIR / "01_ma_nguon" / "Code"
    if not src_dir.exists():
        return "unknown"
    for pkg in ("tien_xu_ly", "huan_luyen", "ung_dung", "danh_gia"):
        pkg_dir = src_dir / pkg
        if not pkg_dir.exists():
            continue
        for p in sorted(pkg_dir.rglob("*.py")):
            h.update(p.name.encode("utf-8"))
            h.update(p.read_bytes())
    return h.hexdigest()[:16]


def make_tfidf() -> TfidfVectorizer:
    return TfidfVectorizer(
        lowercase=True,
        stop_words="english",
        ngram_range=(1, 2),
        max_features=8000,
        sublinear_tf=True,
    )


def load_dataset_splits(spec: Dict[str, str]) -> Tuple[Any, Any, Any, np.ndarray, np.ndarray, np.ndarray, LabelEncoder, List[str]]:
    ds_dir = DATA_PROC_DIR / spec["group"] / spec["name"]
    df_train = pd.read_csv(ds_dir / "train.csv")
    df_val = pd.read_csv(ds_dir / "val.csv")
    df_test = pd.read_csv(ds_dir / "test.csv")

    le = LabelEncoder()
    y_train = le.fit_transform(df_train["label"].astype(str))
    y_val = le.transform(df_val["label"].astype(str))
    y_test = le.transform(df_test["label"].astype(str))

    if spec["type"] == "text":
        return (
            df_train["text"].astype(str).tolist(),
            df_val["text"].astype(str).tolist(),
            df_test["text"].astype(str).tolist(),
            y_train,
            y_val,
            y_test,
            le,
            [],
        )

    feat_cols = [c for c in df_train.columns if c != "label"]
    return (
        df_train[feat_cols].to_numpy(dtype=np.float32),
        df_val[feat_cols].to_numpy(dtype=np.float32),
        df_test[feat_cols].to_numpy(dtype=np.float32),
        y_train,
        y_val,
        y_test,
        le,
        feat_cols,
    )


_XGB_CUDA_CACHE: bool | None = None


def _xgboost_cuda_available() -> bool:
    global _XGB_CUDA_CACHE
    if _XGB_CUDA_CACHE is not None:
        return _XGB_CUDA_CACHE
    try:
        X_probe = np.array([[0.0, 1.0], [1.0, 0.0], [0.0, 0.0], [1.0, 1.0]], dtype=np.float32)
        y_probe = np.array([0, 1, 0, 1], dtype=np.int32)
        probe = XGBClassifier(
            n_estimators=1,
            max_depth=2,
            tree_method="hist",
            device="cuda",
            eval_metric="logloss",
            random_state=RANDOM_STATE,
        )
        probe.fit(X_probe, y_probe)
        _XGB_CUDA_CACHE = True
    except Exception:
        _XGB_CUDA_CACHE = False
    return _XGB_CUDA_CACHE


def build_candidate_configs(model_key: str, ds_type: str) -> List[Dict[str, Any]]:
    if model_key == "naive_bayes":
        cls = ComplementNB if ds_type == "text" else MultinomialNB
        return [{"cls": cls, "params": {"alpha": a}, "calibrated_cv": False} for a in (0.1, 0.5, 1.0)]
    if model_key == "logistic_regression":
        return [
            {"cls": LogisticRegression, "params": {"C": c, "max_iter": 1000, "random_state": RANDOM_STATE}, "calibrated_cv": False}
            for c in (0.5, 1.0, 5.0, 10.0)
        ]
    if model_key == "linear_svc":
        return [
            {"cls": "linear_svc", "params": {"C": c, "max_iter": 3000, "random_state": RANDOM_STATE}, "calibrated_cv": True}
            for c in (0.5, 1.0, 2.0)
        ]
    if model_key == "random_forest":
        if ds_type == "tabular":
            # Giới hạn độ sâu & n_jobs hợp lý cho bài toán tabular 450 lớp (~95k mẫu) để tránh tràn RAM và phình file .joblib
            return [
                {
                    "cls": RandomForestClassifier,
                    "params": {
                        "n_estimators": n,
                        "max_depth": d,
                        "min_samples_leaf": 1,
                        "random_state": RANDOM_STATE,
                        "n_jobs": 4,
                    },
                    "calibrated_cv": True,
                }
                for n in (80, 100)
                for d in (45, 60)
            ]
        return [
            {
                "cls": RandomForestClassifier,
                "params": {"n_estimators": n, "max_depth": d, "random_state": RANDOM_STATE, "n_jobs": -1},
                "calibrated_cv": True,
            }
            for n in (150, 250)
            for d in (None, 25)
        ]
    if model_key == "xgboost":
        colsample = 0.3 if ds_type == "text" else 0.8
        n_list = (180, 250) if ds_type == "text" else (80, 140)
        use_cuda = ds_type == "tabular" and _xgboost_cuda_available()
        base_extra: Dict[str, Any] = {"device": "cuda", "n_jobs": 4} if use_cuda else {"n_jobs": -1}
        return [
            {
                "cls": XGBClassifier,
                "params": {
                    "n_estimators": n,
                    "max_depth": d,
                    "learning_rate": 0.15,
                    "subsample": 0.8,
                    "colsample_bytree": colsample,
                    "tree_method": "hist",
                    "random_state": RANDOM_STATE,
                    "eval_metric": "mlogloss",
                    **base_extra,
                },
                "calibrated_cv": False,
            }
            for n in n_list
            for d in (4, 6)
        ]
    if model_key == "dummy_baseline":
        return [{"cls": DummyClassifier, "params": {"strategy": "most_frequent"}, "calibrated_cv": False}]
    raise ValueError(f"Unknown model_key: {model_key}")


def instantiate_estimator(cfg: Dict[str, Any], ds_type: str, y_train: np.ndarray, force_calibrate: bool = False) -> Any:
    min_class_count = int(np.bincount(y_train).min())
    cv = min(3, min_class_count)

    if cfg["cls"] == "linear_svc":
        base = LinearSVC(**cfg["params"])
    else:
        base = cfg["cls"](**cfg["params"])

    use_cal = (cfg["calibrated_cv"] or force_calibrate) and cv >= 2
    if ds_type == "text":
        # Đặt TfidfVectorizer bên trong Pipeline để mỗi fold CV calibration tự fit độc lập
        pipe = Pipeline([("tfidf", make_tfidf()), ("clf", base)])
        if use_cal:
            return CalibratedClassifierCV(estimator=pipe, method="sigmoid", cv=cv)
        return pipe

    if use_cal:
        return CalibratedClassifierCV(estimator=base, method="sigmoid", cv=cv)
    return base


def compute_multiclass_brier(y_true: np.ndarray, probs: np.ndarray) -> float:
    n_classes = probs.shape[1]
    y_onehot = np.eye(n_classes, dtype=np.float64)[y_true]
    return float(np.mean(np.sum((probs - y_onehot) ** 2, axis=1)))


def compute_ece_and_bins(y_true: np.ndarray, probs: np.ndarray, n_bins: int = 10) -> Tuple[float, List[Dict[str, Any]]]:
    """Top-label ECE với 10 bin đều [0.0, 0.1), ..., [0.9, 1.0]."""
    confidences = probs.max(axis=1)
    preds = probs.argmax(axis=1)
    accuracies = (preds == y_true).astype(np.float64)

    bin_edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    bins_info: List[Dict[str, Any]] = []
    n = len(y_true)

    for b in range(n_bins):
        lo, hi = float(bin_edges[b]), float(bin_edges[b + 1])
        if b < n_bins - 1:
            mask = (confidences >= lo) & (confidences < hi)
        else:
            mask = (confidences >= lo) & (confidences <= hi)
        cnt = int(mask.sum())
        if cnt > 0:
            avg_conf = float(confidences[mask].mean())
            avg_acc = float(accuracies[mask].mean())
            ece += (cnt / n) * abs(avg_acc - avg_conf)
        else:
            avg_conf = 0.0
            avg_acc = 0.0
        bins_info.append(
            {
                "bin": f"[{lo:.1f}, {hi:.1f}]",
                "count": cnt,
                "mean_confidence": round(avg_conf, 4),
                "empirical_accuracy": round(avg_acc, 4),
            }
        )
    return round(float(ece), 4), bins_info


def bootstrap_ci(y_true: np.ndarray, y_pred: np.ndarray, n_boot: int = 1000, seed: int = RANDOM_STATE) -> Dict[str, List[float]]:
    rng = np.random.default_rng(seed)
    n = len(y_true)
    accs, f1s = [], []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        yt = y_true[idx]
        yp = y_pred[idx]
        accs.append(accuracy_score(yt, yp))
        f1s.append(f1_score(yt, yp, average="macro", zero_division=0))
    return {
        "accuracy_ci95": [round(float(np.percentile(accs, 2.5)), 4), round(float(np.percentile(accs, 97.5)), 4)],
        "macro_f1_ci95": [round(float(np.percentile(f1s, 2.5)), 4), round(float(np.percentile(f1s, 97.5)), 4)],
    }


def evaluate_probabilities(
    y_true: np.ndarray,
    probs: np.ndarray,
    n_classes: int,
) -> Dict[str, Any]:
    y_pred = probs.argmax(axis=1)
    top3_acc = float(top_k_accuracy_score(y_true, probs, k=min(3, n_classes), labels=list(range(n_classes))))
    ll = float(log_loss(y_true, probs, labels=list(range(n_classes))))
    brier = compute_multiclass_brier(y_true, probs)
    ece, bins_info = compute_ece_and_bins(y_true, probs, n_bins=10)
    ci = bootstrap_ci(y_true, y_pred)

    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "weighted_f1": round(float(f1_score(y_true, y_pred, average="weighted", zero_division=0)), 4),
        "top3_accuracy": round(top3_acc, 4),
        "log_loss": round(ll, 4),
        "brier_score": round(brier, 4),
        "ece_10bins": ece,
        "mean_confidence_pct": round(float(probs.max(axis=1).mean() * 100.0), 2),
        "accuracy_ci95": ci["accuracy_ci95"],
        "macro_f1_ci95": ci["macro_f1_ci95"],
        "reliability_bins": bins_info,
        "y_pred": y_pred,
    }


def measure_single_query_e2e_latency(model: Any, X_test: Any, n_trials: int = 30) -> Tuple[float, float]:
    latencies = []
    n_samples = len(X_test)
    for i in range(min(n_trials, n_samples)):
        sample = [X_test[i]] if isinstance(X_test, list) else X_test[i : i + 1]
        t0 = time.perf_counter()
        if hasattr(model, "predict_proba"):
            _ = model.predict_proba(sample)
        else:
            _ = model.predict(sample)
        latencies.append((time.perf_counter() - t0) * 1000.0)
    return round(float(np.median(latencies)), 4), round(float(np.percentile(latencies, 95)), 4)


def tune_and_evaluate(
    model_key: str,
    ds_type: str,
    X_train: Any,
    X_val: Any,
    X_test: Any,
    y_train: np.ndarray,
    y_val: np.ndarray,
    y_test: np.ndarray,
    n_classes: int,
) -> Tuple[Any, Dict[str, Any], np.ndarray, np.ndarray]:
    candidates = build_candidate_configs(model_key, ds_type)
    best_val_f1 = -1.0
    best_model = None
    best_params: Dict[str, Any] = {}
    best_fit_time = 0.0
    t_tune_start = time.perf_counter()

    for cfg in candidates:
        t0 = time.perf_counter()
        clf = instantiate_estimator(cfg, ds_type, y_train, force_calibrate=False)
        clf.fit(X_train, y_train)
        if isinstance(clf, XGBClassifier) and clf.get_params().get("device") == "cuda":
            # Chuyển booster về CPU sau khi fit để suy luận trên CPU không cảnh báo và tương thích mọi máy
            clf.set_params(device="cpu")
            clf.get_booster().set_param({"device": "cpu"})
        fit_time = time.perf_counter() - t0

        val_pred = clf.predict(X_val)
        val_f1 = float(f1_score(y_val, val_pred, average="macro", zero_division=0))
        if val_f1 > best_val_f1:
            best_val_f1 = val_f1
            best_model = clf
            best_params = cfg["params"]
            best_fit_time = fit_time
            best_cfg = cfg
        else:
            del clf
            if ds_type == "tabular":
                gc.collect()

    # Với các mô hình Text có xác suất chưa hiệu chuẩn (LR/NB), thử thêm CV sigmoid và chỉ chọn nếu cải thiện Validation LogLoss
    if ds_type == "text" and model_key in ("logistic_regression", "naive_bayes"):
        t_cal0 = time.perf_counter()
        cal_clf = instantiate_estimator(best_cfg, ds_type, y_train, force_calibrate=True)
        cal_clf.fit(X_train, y_train)
        cal_fit_time = time.perf_counter() - t_cal0
        ll_uncal = float(log_loss(y_val, best_model.predict_proba(X_val), labels=list(range(n_classes))))
        ll_cal = float(log_loss(y_val, cal_clf.predict_proba(X_val), labels=list(range(n_classes))))
        if ll_cal < ll_uncal:
            best_model = cal_clf
            best_fit_time = cal_fit_time
            best_val_f1 = float(f1_score(y_val, cal_clf.predict(X_val), average="macro", zero_division=0))

    tuning_total_time = round(time.perf_counter() - t_tune_start, 3)

    val_probs = best_model.predict_proba(X_val)
    # Chỉ đo đúng batch Test cho batch_infer_ms_per_sample
    t1 = time.perf_counter()
    test_probs = best_model.predict_proba(X_test)
    batch_infer_ms = round(((time.perf_counter() - t1) * 1000.0) / max(1, len(y_test)), 4)

    e2e_med_ms, e2e_p95_ms = measure_single_query_e2e_latency(best_model, X_test)
    test_eval = evaluate_probabilities(y_test, test_probs, n_classes)

    metrics = {
        "val_macro_f1": round(best_val_f1, 4),
        "test_macro_f1": test_eval["macro_f1"],
        "test_accuracy": test_eval["accuracy"],
        "test_weighted_f1": test_eval["weighted_f1"],
        "test_top3_accuracy": test_eval["top3_accuracy"],
        "test_log_loss": test_eval["log_loss"],
        "test_brier_score": test_eval["brier_score"],
        "test_ece_10bins": test_eval["ece_10bins"],
        "mean_confidence_pct": test_eval["mean_confidence_pct"],
        "accuracy_ci95": test_eval["accuracy_ci95"],
        "macro_f1_ci95": test_eval["macro_f1_ci95"],
        "fit_winner_time_s": round(best_fit_time, 3),
        "tuning_total_time_s": tuning_total_time,
        "batch_infer_ms_per_sample": batch_infer_ms,
        "model_single_query_median_ms": e2e_med_ms,
        "model_single_query_p95_ms": e2e_p95_ms,
        "best_params": json.dumps(best_params, ensure_ascii=False),
        "reliability_bins": test_eval["reliability_bins"],
        "y_pred": test_eval["y_pred"],
    }
    return best_model, metrics, val_probs, test_probs


def optimize_ensemble_weights_on_val(
    val_probs_map: Dict[str, np.ndarray],
    y_val: np.ndarray,
    n_classes: int,
) -> Tuple[Dict[str, float], float]:
    """Tìm trọng số (w_lr, w_svc, w_nb) tối ưu Validation LogLoss (không chạm tới Test)."""
    p_lr = val_probs_map["logistic_regression"]
    p_svc = val_probs_map["linear_svc"]
    p_nb = val_probs_map["naive_bayes"]

    best_loss = float("inf")
    best_w = {"logistic_regression": 1.0, "linear_svc": 0.0, "naive_bayes": 0.0}
    steps = np.linspace(0.0, 1.0, 21)

    for w_lr in steps:
        for w_svc in steps:
            w_nb = round(1.0 - w_lr - w_svc, 4)
            if w_nb < -1e-6:
                continue
            w_nb = max(0.0, w_nb)
            p_ens = w_lr * p_lr + w_svc * p_svc + w_nb * p_nb
            ll = float(log_loss(y_val, p_ens, labels=list(range(n_classes))))
            if ll < best_loss:
                best_loss = ll
                best_w = {
                    "logistic_regression": round(float(w_lr), 2),
                    "linear_svc": round(float(w_svc), 2),
                    "naive_bayes": round(float(w_nb), 2),
                }
    return best_w, round(best_loss, 4)


def save_confusion_matrix_plot(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    class_names: List[str],
    title: str,
    out_path: Path,
) -> None:
    cm = confusion_matrix(y_true, y_pred)
    fig_size = max(9, min(18, len(class_names) * 0.42))
    fig, ax = plt.subplots(figsize=(fig_size, fig_size * 0.88))
    show_labels = len(class_names) <= 25
    sns.heatmap(
        cm,
        annot=show_labels,
        fmt="d",
        cmap="Blues",
        xticklabels=class_names if show_labels else False,
        yticklabels=class_names if show_labels else False,
        ax=ax,
    )
    ax.set_title(title, fontsize=12)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")
    if show_labels:
        plt.xticks(rotation=45, ha="right", fontsize=8)
        plt.yticks(rotation=0, fontsize=8)
    plt.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=140)
    plt.close(fig)


def save_reliability_diagram(ds_name: str, model_bins: Dict[str, List[Dict[str, Any]]], out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(7, 6))
    ax.plot([0, 1], [0, 1], "k--", label="Perfectly calibrated")
    for mk, bins in model_bins.items():
        xs = [b["mean_confidence"] for b in bins if b["count"] > 0]
        ys = [b["empirical_accuracy"] for b in bins if b["count"] > 0]
        ax.plot(xs, ys, marker="o", label=mk)
    ax.set_title(f"Reliability Diagram (10 uniform bins) — {ds_name}")
    ax.set_xlabel("Mean Predicted Confidence")
    ax.set_ylabel("Empirical Accuracy")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.legend()
    plt.tight_layout()
    fig.savefig(out_path, dpi=140)
    plt.close(fig)


def save_comparison_chart(df_results: pd.DataFrame, out_path: Path) -> None:
    df_main = df_results[df_results["model"] != "dummy_baseline"].copy()
    fig, ax = plt.subplots(figsize=(11, 5.5))
    sns.barplot(data=df_main, x="dataset", y="test_macro_f1", hue="model", ax=ax)
    ax.set_title("So sánh Macro F1-score của 5 mô hình trên 3 bộ dữ liệu (Test)", fontsize=13)
    ax.set_ylabel("Macro F1-score")
    ax.set_xlabel("Bộ dữ liệu")
    ax.set_ylim(0, 1.08)
    ax.legend(title="Mô hình", bbox_to_anchor=(1.02, 1), loc="upper left")
    plt.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def save_tabular_clarification_profiles(path, X_train, y_train, labels, columns, scope):
    """Lưu tần suất triệu chứng theo nhãn chỉ từ tập Train."""
    profiles = {}
    for index, label in enumerate(labels):
        rows = X_train[y_train == index]
        frequencies = rows.mean(axis=0)
        profiles[str(label)] = {
            col: round(float(frequencies[i]), 3)
            for i, col in enumerate(columns) if frequencies[i] >= 0.15
        }
    provenance = {key: scope[key] for key in ("run_id", "split_run_id", "feature_schema_hash")}
    with path.open("w", encoding="utf-8") as output:
        json.dump({**provenance, "profiles": profiles}, output, ensure_ascii=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="Huấn luyện độc lập 5 mô hình ML trên từng bộ dữ liệu.")
    parser.add_argument(
        "--dataset",
        type=str,
        default="all",
        choices=["all", "symptom2disease", "symptom_to_diagnosis", "disease_symptom_extensive"],
    )
    args = parser.parse_args()

    logger = setup_logger()
    run_id = f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    git_commit, git_dirty = get_git_status()
    source_hash = compute_source_hash()

    split_manifest_path = DATA_PROC_DIR / "split_manifest.json"
    split_run_id = "unknown"
    if split_manifest_path.exists():
        with open(split_manifest_path, "r", encoding="utf-8") as f:
            split_run_id = json.load(f).get("split_run_id", "unknown")

    is_full_run = args.dataset == "all"
    if is_full_run:
        active_model_dir = MODEL_DIR / f"_staging_{run_id}"
        active_result_dir = RESULT_DIR / f"_staging_{run_id}"
    else:
        active_model_dir = MODEL_DIR / "runs" / run_id
        active_result_dir = RESULT_DIR / "runs" / run_id

    active_cm_dir = active_result_dir / "confusion_matrix"
    active_detail_dir = active_result_dir / "chi_tiet_tung_to_hop"
    active_model_dir.mkdir(parents=True, exist_ok=True)
    active_result_dir.mkdir(parents=True, exist_ok=True)
    active_cm_dir.mkdir(parents=True, exist_ok=True)
    active_detail_dir.mkdir(parents=True, exist_ok=True)

    model_keys = ["naive_bayes", "logistic_regression", "linear_svc", "random_forest", "xgboost"]
    specs_to_run = DATASET_SPECS if args.dataset == "all" else [s for s in DATASET_SPECS if s["name"] == args.dataset]

    all_rows: List[Dict[str, Any]] = []
    ensemble_rows: List[Dict[str, Any]] = []

    for spec in specs_to_run:
        ds_name = spec["name"]
        ds_type = spec["type"]
        logger.info("[%s] Bắt đầu dataset: %s (%s)", run_id, ds_name, ds_type)

        X_tr, X_va, X_te, y_tr, y_va, y_te, le, feat_cols = load_dataset_splits(spec)
        n_classes = len(le.classes_)

        # 1. DummyClassifier baseline
        _, dummy_m, _, _ = tune_and_evaluate("dummy_baseline", ds_type, X_tr, X_va, X_te, y_tr, y_va, y_te, n_classes)
        all_rows.append(
            {
                "run_id": run_id,
                "split_run_id": split_run_id,
                "dataset": ds_name,
                "dataset_type": ds_type,
                "model": "dummy_baseline",
                "val_macro_f1": dummy_m["val_macro_f1"],
                "test_macro_f1": dummy_m["test_macro_f1"],
                "test_accuracy": dummy_m["test_accuracy"],
                "test_weighted_f1": dummy_m["test_weighted_f1"],
                "test_top3_accuracy": dummy_m["test_top3_accuracy"],
                "test_log_loss": dummy_m["test_log_loss"],
                "test_brier_score": dummy_m["test_brier_score"],
                "test_ece_10bins": dummy_m["test_ece_10bins"],
                "mean_confidence_pct": dummy_m["mean_confidence_pct"],
                "accuracy_ci95": json.dumps(dummy_m["accuracy_ci95"]),
                "macro_f1_ci95": json.dumps(dummy_m["macro_f1_ci95"]),
                "fit_winner_time_s": dummy_m["fit_winner_time_s"],
                "tuning_total_time_s": dummy_m["tuning_total_time_s"],
                "batch_infer_ms_per_sample": dummy_m["batch_infer_ms_per_sample"],
                "model_single_query_median_ms": dummy_m["model_single_query_median_ms"],
                "model_single_query_p95_ms": dummy_m["model_single_query_p95_ms"],
                "best_params": dummy_m["best_params"],
            }
        )

        ds_model_dir = active_model_dir / ds_name
        ds_model_dir.mkdir(parents=True, exist_ok=True)
        feature_scope_meta: Dict[str, Any] = {}
        if ds_type == "tabular" and feat_cols:
            col_sums = X_tr.sum(axis=0)
            supported_cols = [c for idx, c in enumerate(feat_cols) if float(col_sums[idx]) > 0.0]
            zero_train_cols = [c for idx, c in enumerate(feat_cols) if float(col_sums[idx]) == 0.0]
            schema_hash = hashlib.sha256(json.dumps(feat_cols, ensure_ascii=False).encode("utf-8")).hexdigest()
            feature_scope_meta = {
                "dataset": ds_name,
                "run_id": run_id,
                "split_run_id": split_run_id,
                "feature_schema_hash": schema_hash,
                "n_total_features": len(feat_cols),
                "n_supported_features": len(supported_cols),
                "n_zero_train_features": len(zero_train_cols),
                "supported_feature_cols": supported_cols,
                "zero_train_feature_cols": zero_train_cols,
            }
            with open(ds_model_dir / "feature_scope_metadata.json", "w", encoding="utf-8") as f:
                json.dump(feature_scope_meta, f, ensure_ascii=False, indent=2)
            save_tabular_clarification_profiles(
                ds_model_dir / "clarification_profiles.json", X_tr, y_tr, le.classes_, feat_cols, feature_scope_meta
            )
        val_probs_map: Dict[str, np.ndarray] = {}
        test_probs_map: Dict[str, np.ndarray] = {}
        reliability_map: Dict[str, List[Dict[str, Any]]] = {}
        single_best_f1 = -1.0
        single_best_row: Dict[str, Any] = {}

        for mk in model_keys:
            clf, m, val_p, test_p = tune_and_evaluate(mk, ds_type, X_tr, X_va, X_te, y_tr, y_va, y_te, n_classes)
            val_probs_map[mk] = val_p
            test_probs_map[mk] = test_p
            reliability_map[mk] = m["reliability_bins"]

            cls_report = classification_report(
                y_te, m["y_pred"], target_names=[str(c) for c in le.classes_], output_dict=True, zero_division=0
            )
            cm_arr = confusion_matrix(y_te, m["y_pred"]).tolist()

            detail_payload = {
                "run_id": run_id,
                "split_run_id": split_run_id,
                "dataset": ds_name,
                "model": mk,
                "class_names": [str(c) for c in le.classes_],
                "reliability_bins": m["reliability_bins"],
                "classification_report": cls_report,
                "confusion_matrix": cm_arr,
            }
            with open(active_detail_dir / f"{ds_name}_{mk}.json", "w", encoding="utf-8") as f:
                json.dump(detail_payload, f, ensure_ascii=False, indent=2)

            bundle = {
                "run_id": run_id,
                "split_run_id": split_run_id,
                "dataset": ds_name,
                "dataset_type": ds_type,
                "uses_raw_text_pipeline": ds_type == "text",
                "model_key": mk,
                "model": clf,
                "vectorizer": None,
                "feature_cols": feat_cols,
                "supported_feature_cols": feature_scope_meta.get("supported_feature_cols"),
                "zero_train_feature_cols": feature_scope_meta.get("zero_train_feature_cols"),
                "feature_schema_hash": feature_scope_meta.get("feature_schema_hash"),
                "label_encoder": le,
                "metrics": {k: v for k, v in m.items() if k not in ("y_pred", "reliability_bins")},
            }
            joblib.dump(bundle, ds_model_dir / f"{mk}.joblib", compress=3)

            save_confusion_matrix_plot(
                y_te, m["y_pred"], [str(c) for c in le.classes_],
                f"Confusion Matrix: {ds_name} | {mk}",
                active_cm_dir / f"{ds_name}_{mk}.png",
            )

            row = {
                "run_id": run_id,
                "split_run_id": split_run_id,
                "dataset": ds_name,
                "dataset_type": ds_type,
                "model": mk,
                "val_macro_f1": m["val_macro_f1"],
                "test_macro_f1": m["test_macro_f1"],
                "test_accuracy": m["test_accuracy"],
                "test_weighted_f1": m["test_weighted_f1"],
                "test_top3_accuracy": m["test_top3_accuracy"],
                "test_log_loss": m["test_log_loss"],
                "test_brier_score": m["test_brier_score"],
                "test_ece_10bins": m["test_ece_10bins"],
                "mean_confidence_pct": m["mean_confidence_pct"],
                "accuracy_ci95": json.dumps(m["accuracy_ci95"]),
                "macro_f1_ci95": json.dumps(m["macro_f1_ci95"]),
                "fit_winner_time_s": m["fit_winner_time_s"],
                "tuning_total_time_s": m["tuning_total_time_s"],
                "batch_infer_ms_per_sample": m["batch_infer_ms_per_sample"],
                "model_single_query_median_ms": m["model_single_query_median_ms"],
                "model_single_query_p95_ms": m["model_single_query_p95_ms"],
                "best_params": m["best_params"],
            }
            all_rows.append(row)
            if m["val_macro_f1"] > single_best_f1:
                single_best_f1 = m["val_macro_f1"]
                single_best_row = row

            logger.info(
                "  [%s] ValF1=%.4f | TestF1=%.4f | Acc=%.4f | Top3=%.4f | LogLoss=%.4f | Brier=%.4f | ECE=%.4f",
                mk, m["val_macro_f1"], m["test_macro_f1"], m["test_accuracy"],
                m["test_top3_accuracy"], m["test_log_loss"], m["test_brier_score"], m["test_ece_10bins"],
            )

        save_reliability_diagram(ds_name, reliability_map, active_result_dir / f"reliability_{ds_name}.png")

        # Tìm trọng số Ensemble tối ưu theo Validation LogLoss
        best_w, best_val_ll = optimize_ensemble_weights_on_val(val_probs_map, y_va, n_classes)
        ens_test_probs = (
            best_w["logistic_regression"] * test_probs_map["logistic_regression"]
            + best_w["linear_svc"] * test_probs_map["linear_svc"]
            + best_w["naive_bayes"] * test_probs_map["naive_bayes"]
        )
        ens_eval = evaluate_probabilities(y_te, ens_test_probs, n_classes)
        is_equal_single = (
            abs(ens_eval["macro_f1"] - single_best_row["test_macro_f1"]) < 1e-6
            and abs(ens_eval["log_loss"] - single_best_row["test_log_loss"]) < 1e-6
        )
        if is_equal_single:
            ens_note = f"Tương đương mô hình đơn ({single_best_row['model']})"
        elif ens_eval["macro_f1"] > single_best_row["test_macro_f1"] and ens_eval["log_loss"] < single_best_row["test_log_loss"]:
            ens_note = "Ensemble tốt hơn cả Macro F1 và LogLoss"
        else:
            ens_note = "Ensemble không vượt toàn diện so với mô hình đơn tốt nhất (xem chi tiết F1 vs LogLoss)"

        ens_row = {
            "run_id": run_id,
            "dataset": ds_name,
            "weights_selected_on_val": best_w,
            "val_log_loss": best_val_ll,
            "best_single_model": single_best_row["model"],
            "best_single_test_macro_f1": single_best_row["test_macro_f1"],
            "best_single_test_log_loss": single_best_row["test_log_loss"],
            "ensemble_test_macro_f1": ens_eval["macro_f1"],
            "ensemble_test_accuracy": ens_eval["accuracy"],
            "ensemble_test_log_loss": ens_eval["log_loss"],
            "ensemble_test_brier_score": ens_eval["brier_score"],
            "ensemble_test_ece_10bins": ens_eval["ece_10bins"],
            "note": ens_note,
        }
        ensemble_rows.append(ens_row)

    df_res = pd.DataFrame(all_rows)
    with open(active_result_dir / "ket_qua_15_to_hop.json", "w", encoding="utf-8") as f:
        json.dump(all_rows, f, ensure_ascii=False, indent=2)
    df_res.to_csv(active_result_dir / "ket_qua_15_to_hop.csv", index=False)

    with open(active_result_dir / "ket_qua_ensemble_doi_chung.json", "w", encoding="utf-8") as f:
        json.dump(ensemble_rows, f, ensure_ascii=False, indent=2)

    save_comparison_chart(df_res, active_result_dir / "bieu_do_so_sanh_macro_f1.png")

    manifest = {
        "run_id": run_id,
        "split_run_id": split_run_id,
        "scope": "full_15_combinations" if is_full_run else f"partial_dataset_{args.dataset}",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "random_state": RANDOM_STATE,
        "git_commit": git_commit,
        "git_dirty": git_dirty,
        "source_hash": source_hash,
        "python_version": platform.python_version(),
        "libraries": {
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scikit_learn": sklearn.__version__,
            "xgboost": xgboost.__version__,
        },
        "models_count": len([r for r in all_rows if r["model"] != "dummy_baseline"]),
    }
    with open(active_result_dir / "manifest_run.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    if is_full_run:
        # Publish nguyên tử từ staging sang thư mục chính thức sau khi đã hoàn tất 100%
        for spec in DATASET_SPECS:
            dst_m = MODEL_DIR / spec["name"]
            if dst_m.exists():
                shutil.rmtree(dst_m)
            shutil.move(str(active_model_dir / spec["name"]), str(dst_m))
        if active_model_dir.exists():
            shutil.rmtree(active_model_dir)

        for fname in ("ket_qua_15_to_hop.json", "ket_qua_15_to_hop.csv", "ket_qua_ensemble_doi_chung.json", "bieu_do_so_sanh_macro_f1.png", "manifest_run.json"):
            shutil.move(str(active_result_dir / fname), str(RESULT_DIR / fname))
        for spec in DATASET_SPECS:
            rf = f"reliability_{spec['name']}.png"
            shutil.move(str(active_result_dir / rf), str(RESULT_DIR / rf))
        for sub in ("confusion_matrix", "chi_tiet_tung_to_hop"):
            dst_sub = RESULT_DIR / sub
            if dst_sub.exists():
                shutil.rmtree(dst_sub)
            shutil.move(str(active_result_dir / sub), str(dst_sub))
        if active_result_dir.exists():
            shutil.rmtree(active_result_dir)
        logger.info("HOÀN TẤT FULL RUN %s! Đã publish an toàn tại %s", run_id, RESULT_DIR)
    else:
        logger.info("HOÀN TẤT PARTIAL RUN %s! Lưu cách ly tại %s (không ghi đè bản chính thức).", run_id, active_result_dir)


if __name__ == "__main__":
    main()
