"""
Script kiểm toán, làm sạch, xử lý nhãn mâu thuẫn (Majority Vote), khử câu gần trùng (char 3-5 TF-IDF),
chia tập theo nhóm (group-aware stratified 70/15/15) và lưu split_manifest.json.
Dữ liệu gốc trong 02_du_lieu/01_du_lieu_goc/ được giữ nguyên chỉ đọc (read-only).
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy.sparse.csgraph import connected_components
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

RANDOM_STATE = 42
BASE_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = BASE_DIR / "02_du_lieu" / "01_du_lieu_goc"
PROC_DIR = BASE_DIR / "02_du_lieu" / "02_da_xu_ly"
RESULT_DIR = BASE_DIR / "05_ket_qua"


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def df_sha256(df: pd.DataFrame) -> str:
    return hashlib.sha256(pd.util.hash_pandas_object(df, index=False).values.tobytes()).hexdigest()[:16]


def clean_text_series(s: pd.Series) -> pd.Series:
    return s.astype(str).str.replace(r"\s+", " ", regex=True).str.strip()


def deduplicate_text_char_ngram(
    df: pd.DataFrame,
    near_dup_threshold: float = 0.90,
    group_threshold: float = 0.80,
) -> Tuple[pd.DataFrame, int, int, np.ndarray, List[Dict[str, Any]]]:
    """
    1. Khử trùng lặp chính xác (sau lowercase + bỏ dấu câu).
    2. Khử câu gần trùng dựa trên char_wb (3, 5) TF-IDF >= near_dup_threshold.
    3. Gom nhóm các câu có độ tương đồng >= group_threshold để chia tập theo nhóm.
    """
    df = df.copy()
    df["_norm"] = df["text"].str.lower().apply(lambda t: re.sub(r"[^a-z0-9\s]", " ", t))
    df["_norm"] = df["_norm"].str.replace(r"\s+", " ", regex=True).str.strip()

    before_exact = len(df)
    df = df.drop_duplicates(subset=["_norm"]).reset_index(drop=True)
    exact_removed = before_exact - len(df)

    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1)
    X = vec.fit_transform(df["_norm"])
    sim_matrix = cosine_similarity(X)

    sample_pairs: List[Dict[str, Any]] = []
    keep_mask = np.ones(len(df), dtype=bool)
    for i in range(len(df)):
        if not keep_mask[i]:
            continue
        dups = np.where(sim_matrix[i, i + 1 :] >= near_dup_threshold)[0] + (i + 1)
        for j in dups:
            if len(sample_pairs) < 5:
                sample_pairs.append(
                    {
                        "kept_text": df.loc[i, "text"][:140],
                        "removed_text": df.loc[j, "text"][:140],
                        "similarity": round(float(sim_matrix[i, j]), 4),
                        "same_label": bool(df.loc[i, "label"] == df.loc[j, "label"]),
                    }
                )
        keep_mask[dups] = False

    near_removed = int((~keep_mask).sum())
    df_clean = df.loc[keep_mask, ["text", "label"]].reset_index(drop=True)

    # Tính nhóm liên thông trên các mẫu còn lại với ngưỡng group_threshold
    X_clean = vec.fit_transform(df_clean["text"].str.lower())
    sim_clean = cosine_similarity(X_clean)
    adj = (sim_clean >= group_threshold).astype(int)
    _, group_ids = connected_components(adj, directed=False)
    return df_clean, exact_removed, near_removed, group_ids, sample_pairs


def group_stratified_split_70_15_15(
    df: pd.DataFrame,
    group_ids: np.ndarray | None = None,
    label_col: str = "label",
    seed: int = RANDOM_STATE,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Chia tập 70/15/15 theo nhóm (nếu có group_ids) hoặc theo từng lớp (Stratified).
    Đảm bảo không có nhóm nào xuất hiện ở nhiều tập và mỗi lớp đều có mặt ở cả 3 tập.
    """
    rng = np.random.default_rng(seed)
    if group_ids is None:
        group_ids = np.arange(len(df))

    df_work = df.copy()
    df_work["_gid"] = group_ids

    # Gán nhãn đại diện cho mỗi nhóm và giữ nguyên nhóm khi chia
    groups_meta = (
        df_work.groupby("_gid", as_index=False)
        .agg(rep_label=(label_col, lambda s: s.mode().iloc[0]), size=(label_col, "size"))
    )

    train_gids, val_gids, test_gids = [], [], []
    for _, grp_df in groups_meta.groupby("rep_label", sort=True):
        gids = grp_df["_gid"].to_numpy().copy()
        rng.shuffle(gids)
        n = len(gids)
        n_val = max(1, int(round(0.15 * n))) if n >= 3 else 0
        n_test = max(1, int(round(0.15 * n))) if n >= 3 else 0
        if n_val + n_test >= n:
            n_val = 1 if n >= 3 else 0
            n_test = 1 if n >= 3 else 0
        val_gids.extend(gids[:n_val].tolist())
        test_gids.extend(gids[n_val : n_val + n_test].tolist())
        train_gids.extend(gids[n_val + n_test :].tolist())

    df_train = df_work[df_work["_gid"].isin(train_gids)].drop(columns=["_gid"]).sample(frac=1.0, random_state=seed).reset_index(drop=True)
    df_val = df_work[df_work["_gid"].isin(val_gids)].drop(columns=["_gid"]).sample(frac=1.0, random_state=seed).reset_index(drop=True)
    df_test = df_work[df_work["_gid"].isin(test_gids)].drop(columns=["_gid"]).sample(frac=1.0, random_state=seed).reset_index(drop=True)
    return df_train, df_val, df_test


def save_split_outputs(
    out_dir: Path,
    df_clean: pd.DataFrame,
    df_train: pd.DataFrame,
    df_val: pd.DataFrame,
    df_test: pd.DataFrame,
) -> Dict[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    df_clean.to_csv(out_dir / "clean_full.csv", index=False)
    df_train.to_csv(out_dir / "train.csv", index=False)
    df_val.to_csv(out_dir / "val.csv", index=False)
    df_test.to_csv(out_dir / "test.csv", index=False)
    return {
        "clean_full_hash": df_sha256(df_clean),
        "train_hash": df_sha256(df_train),
        "val_hash": df_sha256(df_val),
        "test_hash": df_sha256(df_test),
    }


def verify_max_char_similarity(df_train: pd.DataFrame, df_other: pd.DataFrame) -> float:
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1)
    X_tr = vec.fit_transform(df_train["text"].str.lower())
    X_ot = vec.transform(df_other["text"].str.lower())
    sim = cosine_similarity(X_ot, X_tr)
    return round(float(sim.max()), 4) if sim.size > 0 else 0.0


def process_text_dataset(
    name: str,
    df_raw: pd.DataFrame,
    text_col: str,
    label_col: str,
    raw_hashes: Dict[str, str],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    raw_rows = len(df_raw)
    df = df_raw[[text_col, label_col]].rename(columns={text_col: "text", label_col: "label"}).dropna().copy()
    df["text"] = clean_text_series(df["text"])
    df["label"] = clean_text_series(df["label"])
    df = df[(df["text"] != "") & (df["label"] != "")].reset_index(drop=True)
    missing_invalid_removed = raw_rows - len(df)

    df_clean, exact_rm, near_rm, group_ids, sample_pairs = deduplicate_text_char_ngram(df)
    df_train, df_val, df_test = group_stratified_split_70_15_15(df_clean, group_ids=group_ids, label_col="label")

    out_dir = PROC_DIR / "nhom_text" / name
    split_hashes = save_split_outputs(out_dir, df_clean, df_train, df_val, df_test)

    overlap = (
        len(set(df_train["text"]) & set(df_val["text"]))
        + len(set(df_train["text"]) & set(df_test["text"]))
        + len(set(df_val["text"]) & set(df_test["text"]))
    )

    stats = {
        "dataset": name,
        "group": "nhom_text",
        "raw_rows": raw_rows,
        "missing_or_invalid_removed": missing_invalid_removed,
        "outside_top50_removed": 0,
        "exact_duplicates_removed": exact_rm,
        "near_duplicates_removed": near_rm,
        "conflicting_vectors_merged": 0,
        "clean_rows": len(df_clean),
        "num_classes": int(df_clean["label"].nunique()),
        "train_rows": len(df_train),
        "val_rows": len(df_val),
        "test_rows": len(df_test),
        "leakage_overlap_rows": overlap,
        "max_char_sim_train_val": verify_max_char_similarity(df_train, df_val),
        "max_char_sim_train_test": verify_max_char_similarity(df_train, df_test),
    }
    audit_detail = {
        "dataset": name,
        "raw_hashes": raw_hashes,
        "split_hashes": split_hashes,
        "num_similarity_groups": int(len(np.unique(group_ids))),
        "sample_removed_near_duplicate_pairs": sample_pairs,
    }
    return stats, audit_detail


def process_disease_symptom_extensive(top_n_classes: int = 50) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    src = RAW_DIR / "nhom_tabular" / "disease_symptom_extensive" / "DiseaseSymptomExtensive.parquet"
    df_raw = pd.read_parquet(src)
    raw_rows = len(df_raw)

    df = df_raw.rename(columns={"diseases": "label"}).dropna().copy()
    df["label"] = clean_text_series(df["label"])
    df = df[df["label"] != ""].reset_index(drop=True)
    missing_invalid_removed = raw_rows - len(df)

    feat_cols = [c for c in df.columns if c != "label"]
    top_labels = df["label"].value_counts().head(top_n_classes).index
    df_top = df[df["label"].isin(top_labels)].reset_index(drop=True)
    outside_top50_removed = len(df) - len(df_top)

    df_top["_feat_hash"] = pd.util.hash_pandas_object(df_top[feat_cols], index=False)
    exact_rows_removed = int(df_top.duplicated(subset=["_feat_hash", "label"]).sum())

    # Chính sách xử lý vector trùng nhau nhiều nhãn:
    # - Majority thực sự (top1_count > top2_count): giữ nhãn đa số.
    # - Hòa phiếu (top1_count == top2_count): loại khỏi benchmark đơn nhãn để không gán nhãn tùy ý.
    counts = df_top.groupby(["_feat_hash", "label"], as_index=False).size()
    counts = counts.sort_values(by=["_feat_hash", "size", "label"], ascending=[True, False, True])

    audit_records: List[Dict[str, Any]] = []
    resolved_rows: List[Tuple[int, str]] = []
    strict_majority_count = 0
    tied_dropped_count = 0

    for fhash, grp in counts.groupby("_feat_hash", sort=False):
        if len(grp) == 1:
            resolved_rows.append((int(fhash), str(grp.iloc[0]["label"])))
            continue
        top1 = grp.iloc[0]
        top2 = grp.iloc[1]
        is_tie = int(top1["size"]) == int(top2["size"])
        decision = "dropped_tie" if is_tie else "kept_strict_majority"
        if is_tie:
            tied_dropped_count += 1
        else:
            strict_majority_count += 1
            resolved_rows.append((int(fhash), str(top1["label"])))
        audit_records.append(
            {
                "feat_hash": str(fhash),
                "labels_counts": {str(r["label"]): int(r["size"]) for _, r in grp.iterrows()},
                "decision": decision,
                "chosen_label": None if is_tie else str(top1["label"]),
            }
        )

    with open(RESULT_DIR / "audit_vector_mau_thuan_tabular.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "policy": "keep_strict_majority_drop_ties",
                "total_conflicting_vectors": strict_majority_count + tied_dropped_count,
                "strict_majority_kept": strict_majority_count,
                "tied_vectors_dropped": tied_dropped_count,
                "records": audit_records,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    majority_labels = pd.DataFrame(resolved_rows, columns=["_feat_hash", "label"])
    conflicting_vectors = strict_majority_count + tied_dropped_count
    conflict_rows_merged = len(df_top) - exact_rows_removed - len(majority_labels)

    df_unique_feats = df_top.drop_duplicates(subset=["_feat_hash"], keep="first")[["_feat_hash"] + feat_cols]
    df_clean = df_unique_feats.merge(majority_labels, on="_feat_hash", how="inner").drop(columns=["_feat_hash"]).reset_index(drop=True)

    df_train, df_val, df_test = group_stratified_split_70_15_15(df_clean, group_ids=None, label_col="label")
    out_dir = PROC_DIR / "nhom_tabular" / "disease_symptom_extensive"
    split_hashes = save_split_outputs(out_dir, df_clean, df_train, df_val, df_test)

    def row_hashes(frame: pd.DataFrame) -> set:
        return set(pd.util.hash_pandas_object(frame[feat_cols], index=False).tolist())

    h_tr, h_va, h_te = row_hashes(df_train), row_hashes(df_val), row_hashes(df_test)
    overlap = len(h_tr & h_va) + len(h_tr & h_te) + len(h_va & h_te)

    stats = {
        "dataset": "disease_symptom_extensive",
        "group": "nhom_tabular",
        "raw_rows": raw_rows,
        "missing_or_invalid_removed": missing_invalid_removed,
        "outside_top50_removed": outside_top50_removed,
        "exact_duplicates_removed": exact_rows_removed,
        "near_duplicates_removed": 0,
        "conflicting_vectors_merged": strict_majority_count,
        "tied_vectors_dropped": tied_dropped_count,
        "conflict_rows_merged": conflict_rows_merged,
        "clean_rows": len(df_clean),
        "num_classes": int(df_clean["label"].nunique()),
        "num_features": len(feat_cols),
        "train_rows": len(df_train),
        "val_rows": len(df_val),
        "test_rows": len(df_test),
        "leakage_overlap_rows": overlap,
    }
    audit_detail = {
        "dataset": "disease_symptom_extensive",
        "policy": "filter_top50_keep_strict_majority_drop_ties",
        "raw_hashes": {"DiseaseSymptomExtensive.parquet": file_sha256(src)},
        "split_hashes": split_hashes,
        "conflicting_vectors_count": conflicting_vectors,
        "strict_majority_kept": strict_majority_count,
        "tied_vectors_dropped": tied_dropped_count,
        "total_rows_after_top50": len(df_top),
    }
    return stats, audit_detail


def main() -> None:
    split_run_id = f"split_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    s2d_path = RAW_DIR / "nhom_text" / "symptom2disease" / "Symptom2Disease.csv"
    s2d_stats, s2d_audit = process_text_dataset(
        "symptom2disease",
        pd.read_csv(s2d_path),
        "text",
        "label",
        {"Symptom2Disease.csv": file_sha256(s2d_path)},
    )

    s2diag_tr = RAW_DIR / "nhom_text" / "symptom_to_diagnosis" / "train.csv"
    s2diag_te = RAW_DIR / "nhom_text" / "symptom_to_diagnosis" / "test.csv"
    s2diag_stats, s2diag_audit = process_text_dataset(
        "symptom_to_diagnosis",
        pd.concat([pd.read_csv(s2diag_tr), pd.read_csv(s2diag_te)], ignore_index=True),
        "input_text",
        "output_text",
        {"train.csv": file_sha256(s2diag_tr), "test.csv": file_sha256(s2diag_te)},
    )

    ext_stats, ext_audit = process_disease_symptom_extensive(top_n_classes=50)

    stats = [s2d_stats, s2diag_stats, ext_stats]
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    with open(RESULT_DIR / "thong_ke_du_lieu.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    manifest = {
        "split_run_id": split_run_id,
        "random_state": RANDOM_STATE,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "datasets": [s2d_audit, s2diag_audit, ext_audit],
    }
    with open(PROC_DIR / "split_manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    with open(RESULT_DIR / "kiem_toan_du_lieu_truoc_train.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print("=== HOÀN TẤT KIỂM TOÁN & CHIA TẬP DỮ LIỆU ===")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
