"""Huấn luyện nhánh C trên vector triệu chứng thưa."""
import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.linear_model import SGDClassifier
from sklearn.naive_bayes import BernoulliNB, MultinomialNB
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import LabelEncoder, PolynomialFeatures

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ung_dung.tu_dien_benh_hoc import TABULAR_SYMPTOM_ALIASES

ROOT = Path(__file__).resolve().parents[3]
DATASET = "disease_symptom_extensive"
DATA = ROOT / "02_du_lieu" / "02_da_xu_ly" / "nhom_tabular" / DATASET
MODEL_ROOT = ROOT / "03_mo_hinh"
RESULT_ROOT = ROOT / "09_ket_qua" / "nghiem_thu_nhanh_c_thua_20261214"
SEED = 20261214


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_split(split, columns):
    frame = pd.read_csv(DATA / f"{split}.csv")
    return sparse.csr_matrix(frame[columns].to_numpy(dtype=np.float32)), frame["label"].astype(str)


def symptom_masks(matrix, seed):
    """Giữ đúng k triệu chứng dương và chỉ số hàng nguồn."""
    rng = np.random.default_rng(seed)
    counts = np.diff(matrix.indptr)
    for k in (2, 3, 4):
        rows = np.flatnonzero(counts >= k)
        cols = np.concatenate([
            rng.choice(matrix.indices[matrix.indptr[i]:matrix.indptr[i + 1]], k, replace=False)
            for i in rows
        ]) if rows.size else np.empty(0, dtype=np.int32)
        projected = sparse.csr_matrix(
            (np.ones(cols.size, dtype=np.float32), cols, np.arange(0, cols.size + 1, k)),
            shape=(len(rows), matrix.shape[1]),
        )
        yield k, rows, projected


def score(model, partitions):
    scores = {}
    for key, matrix, labels in partitions:
        top1 = top3 = 0
        for start in range(0, len(labels), 1024):
            stop = start + 1024
            probabilities = model.predict_proba(matrix[start:stop])
            indices = np.argsort(-probabilities, axis=1, kind="stable")[:, :3]
            ranked = model.classes_[indices]
            truth = labels[start:stop]
            top1 += int((ranked[:, 0] == truth).sum())
            top3 += int((ranked == truth[:, None]).any(axis=1).sum())
        scores[key] = {"n": len(labels), "top1": top1, "top3": top3}
    scores["sparse"] = {
        metric: sum(scores[k][metric] for k in (2, 3, 4)) for metric in ("n", "top1", "top3")
    }
    return scores


def partitions(matrix, labels, seed):
    return [("full", matrix, labels)] + [
        (k, masked, labels[rows]) for k, rows, masked in symptom_masks(matrix, seed)
    ]


def restrict_columns(matrix, mask):
    restricted = matrix.multiply(mask).tocsr()
    restricted.eliminate_zeros()
    return restricted


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--vietnamese-profile", action="store_true")
    args = parser.parse_args()
    reference = MODEL_ROOT / DATASET / "naive_bayes.joblib"
    baseline = joblib.load(reference)
    columns = baseline["feature_cols"]
    encoder = LabelEncoder()
    train, train_labels = load_split("train", columns)
    y_train = encoder.fit_transform(train_labels)
    assert np.array_equal(encoder.classes_, baseline["label_encoder"].classes_)
    assert set(np.flatnonzero(train.getnnz(axis=0))) == {
        i for i, col in enumerate(columns) if col in baseline["supported_feature_cols"]
    }
    tracked = [DATA / f"{split}.csv" for split in ("train", "val", "test")]
    tracked += [
        ROOT / "02_du_lieu/03_du_lieu_app/vimedical_external_test.csv",
        ROOT / "09_ket_qua/nghiem_thu_nhanh_c_20261214/bo_200_cau.csv",
    ]
    original_sha = {p.relative_to(ROOT).as_posix(): sha256(p) for p in tracked}
    supported = np.asarray(train.getnnz(axis=0) > 0, dtype=np.float32)
    native_columns = np.asarray([col in TABULAR_SYMPTOM_ALIASES for col in columns], dtype=np.float32)
    mask = supported * native_columns if args.vietnamese_profile else supported
    augmentation = list(symptom_masks(restrict_columns(train, mask), SEED))
    fit_X = sparse.vstack([train, *(masked for _, _, masked in augmentation)], format="csr")
    fit_y = np.concatenate([y_train, *(y_train[rows] for _, rows, _ in augmentation)])
    assert np.all(train.data == 1) and len(fit_y) == fit_X.shape[0]

    val, val_labels = load_split("val", columns)
    val_parts = partitions(restrict_columns(val, mask), encoder.transform(val_labels), SEED + 1)
    val_parts[0] = ("full", restrict_columns(val, supported), val_parts[0][2])

    candidates = {
        "multinomial": MultinomialNB(alpha=0.5),
        "bernoulli": BernoulliNB(alpha=0.5),
        "multinomial_pairs": make_pipeline(
            PolynomialFeatures(degree=2, interaction_only=True, include_bias=False),
            MultinomialNB(alpha=0.5),
        ),
        "logistic_sgd": SGDClassifier(
            loss="log_loss", alpha=1e-5, max_iter=30, tol=1e-4,
            average=True, n_jobs=4, random_state=SEED,
        ),
    }
    fit_weights = {}
    if args.vietnamese_profile:
        candidates = {
            "multinomial": MultinomialNB(alpha=0.5),
            "multinomial_weighted": MultinomialNB(alpha=0.5),
            "bernoulli": BernoulliNB(alpha=0.5),
        }
        weights = np.ones(len(fit_y), dtype=np.float32)
        weights[:train.shape[0]] = 0.25
        fit_weights["multinomial_weighted"] = {"sample_weight": weights}
    validation = {"official": score(baseline["model"], val_parts)}
    print("official", validation["official"], flush=True)
    for name, model in candidates.items():
        model.fit(fit_X, fit_y, **fit_weights.get(name, {}))
        validation[name] = score(model, val_parts)
        print(name, validation[name], flush=True)

    chosen = max(candidates, key=lambda key: (
        validation[key]["sparse"]["top1"], validation[key]["sparse"]["top3"], validation[key]["full"]["top1"]
    ))
    winner = candidates[chosen]
    test, test_labels = load_split("test", columns)
    test_parts = partitions(restrict_columns(test, mask), encoder.transform(test_labels), SEED + 2)
    test_parts[0] = ("full", restrict_columns(test, supported), test_parts[0][2])
    test_scores = {"official": score(baseline["model"], test_parts), chosen: score(winner, test_parts)}
    assert original_sha == {p.relative_to(ROOT).as_posix(): sha256(p) for p in tracked}

    run_id = datetime.now().strftime("run_%Y%m%d_%H%M%S_c_sparse")
    if args.vietnamese_profile:
        run_id += "_vi"
    run = MODEL_ROOT / "runs" / run_id / DATASET
    run.mkdir(parents=True)
    model_key = "logistic_regression" if chosen == "logistic_sgd" else "naive_bayes"
    bundle = {
        **baseline, "model": winner, "label_encoder": encoder,
        "model_key": model_key,
        "sparse_training_run_id": run_id, "sparse_training_variant": chosen,
    }
    candidate = run / f"{model_key}.joblib"
    joblib.dump(bundle, candidate, compress=3)
    audit = {
        "run_id": run_id, "candidate_path": candidate.relative_to(ROOT).as_posix(),
        "official_sha256": sha256(reference), "candidate_sha256": sha256(candidate),
        "data_sha256": original_sha, "seeds": {"train": SEED, "validation": SEED + 1, "test": SEED + 2},
        "fit_original_rows": train.shape[0],
        "fit_synthetic_rows_by_k": {k: len(rows) for k, rows, _ in augmentation},
        "sampleable_features": [col for col, active in zip(columns, mask) if active],
        "vietnamese_profile": args.vietnamese_profile,
        "fit_label_counts": dict(Counter(encoder.inverse_transform(fit_y))),
        "selected": chosen, "model_key": model_key, "validation": validation, "test": test_scores,
    }
    result_path = RESULT_ROOT / "tu_dien" if args.vietnamese_profile else RESULT_ROOT
    result_path.mkdir(parents=True, exist_ok=True)
    with (result_path / "huan_luyen.json").open("w", encoding="utf8") as output:
        json.dump(audit, output, ensure_ascii=False, indent=2)
    print(run_id, chosen, test_scores, flush=True)


if __name__ == "__main__":
    main()
