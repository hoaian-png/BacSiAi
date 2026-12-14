"""Chọn mô hình chat nhánh C bằng Validation thưa, giữ Test để đo cuối."""
import hashlib
import json
import sys
from tempfile import NamedTemporaryFile
from pathlib import Path

import joblib
import numpy as np
from scipy import sparse
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.frozen import FrozenEstimator
from sklearn.linear_model import SGDClassifier
from sklearn.pipeline import FeatureUnion, make_pipeline
from sklearn.svm import LinearSVC

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from huan_luyen.huan_luyen_nhanh_c_thua import DATA, DATASET, MODEL_ROOT, load_split, restrict_columns, symptom_masks
from ung_dung.mo_hinh_chat_bang import TabularTextClassifier, apply_training_prior

OUT = Path("09_ket_qua/nghiem_thu_nhanh_c_da_luot_20261214")
SEED = 20261214
POWERS = (0.0, 0.25, 0.5)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def augment(matrix, labels, seed):
    masks = list(symptom_masks(matrix, seed))
    return (sparse.vstack([matrix, *(v for _, _, v in masks)], format="csr"),
            np.concatenate([labels, *(labels[rows] for _, rows, _ in masks)]))


def calibrated_svc(train, labels, calibration, cal_labels):
    fitted = LinearSVC(C=0.35, dual=False, max_iter=800, random_state=SEED).fit(train, labels)
    # Bộ phân loại đã đóng băng. Sigmoid chỉ nhận các dòng Train dành riêng.
    indices = np.arange(len(cal_labels))
    return CalibratedClassifierCV(FrozenEstimator(fitted), method="sigmoid", cv=[(indices, indices)],
                                  ensemble=True).fit(calibration, cal_labels)


def score(model, groups, prior, powers):
    result = {str(power): {} for power in powers}
    for k, rows, matrix in groups:
        predictions = model.predict_proba(matrix)
        for power in powers:
            adjusted = apply_training_prior(predictions, prior, power)
            target = adjusted[np.arange(rows.size), rows, None]
            rank = ((adjusted > target) | ((adjusted == target) & (np.arange(prior.size) < rows[:, None]))).sum(axis=1)
            result[str(power)][str(k)] = {"n": rows.size, "top1": int((rank == 0).sum()), "top3": int((rank < 3).sum())}
    for counts in result.values():
        counts["total"] = {key: sum(counts[str(k)][key] for k in (2, 3, 4)) for key in ("n", "top1", "top3")}
    return result


def masked(matrix, y, seed):
    return [(k, y[rows], x) for k, rows, x in symptom_masks(matrix, seed)]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    snapshots = {split: digest(DATA / f"{split}.csv") for split in ("train", "val", "test")}
    reference = joblib.load(MODEL_ROOT / DATASET / "naive_bayes.joblib")
    columns = reference["feature_cols"]
    encoder = reference["label_encoder"]
    train, labels = load_split("train", columns)
    y = encoder.transform(labels)
    prior = np.bincount(y) / len(y)
    rng = np.random.default_rng(SEED)
    # Giới hạn lớp dày để thực nghiệm đa lớp có thể tái lập trên CPU.
    retained = [rng.permutation(np.flatnonzero(y == c))[:100] for c in range(len(prior))]
    assert min(len(rows) for rows in retained) >= 2
    counts = [max(1, round(len(rows) * .22)) for rows in retained]
    train_ids = np.concatenate([rows[size:] for rows, size in zip(retained, counts)])
    cal_ids = np.concatenate([rows[:size] for rows, size in zip(retained, counts)])
    train_x, train_y = augment(train[train_ids], y[train_ids], SEED)
    cal_x, cal_y = augment(train[cal_ids], y[cal_ids], SEED + 1)
    supported = np.asarray(train.getnnz(axis=0) > 0, dtype=np.float32)
    val, val_labels = load_split("val", columns)
    val_groups = masked(restrict_columns(val, supported), encoder.transform(val_labels), SEED + 2)

    validations = {}
    models = {}

    def measure(name, model, powers=POWERS):
        models[name] = model
        validations[name] = score(model, val_groups, prior, powers)
        print(name, {power: item["total"] for power, item in validations[name].items()}, flush=True)

    measure("naive_bayes", reference["model"])
    measure("logistic_binary", SGDClassifier(loss="log_loss", average=True, max_iter=16, tol=.0002,
                                              alpha=1e-5, n_jobs=4, random_state=SEED).fit(train_x, train_y))
    measure("linear_svc_binary", calibrated_svc(train_x, train_y, cal_x, cal_y))
    vectorizers = FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), max_features=1400, dtype=np.float32)),
        ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), max_features=1900, dtype=np.float32)),
    ])
    textual = TabularTextClassifier(columns, make_pipeline(
        vectorizers, SGDClassifier(loss="log_loss", average=True, max_iter=16, tol=.0002,
                                   alpha=1e-5, n_jobs=4, random_state=SEED),
    )).fit(train_x, train_y)
    measure("logistic_textual", textual)
    name, power = max(
        ((name, float(power)) for name, scores in validations.items() for power in scores),
        key=lambda p: (validations[p[0]][str(p[1])]["total"]["top1"], validations[p[0]][str(p[1])]["total"]["top3"]),
    )
    winner = models[name]
    model_key = {"linear_svc_binary": "linear_svc", "naive_bayes": "naive_bayes"}.get(name, "logistic_regression")
    test, test_labels = load_split("test", columns)
    test_groups = masked(restrict_columns(test, supported), encoder.transform(test_labels), SEED + 3)
    test_powers = {
        variant: max((float(value) for value in scores), key=lambda value: (
            scores[str(value)]["total"]["top1"], scores[str(value)]["total"]["top3"]
        ))
        for variant, scores in validations.items()
    }
    results = {
        "selected": name, "model_key": model_key, "prior_power": power, "hashes": snapshots,
        "train_original_fit": len(train_ids), "train_original_calibration": len(cal_ids),
        "train_fit_with_masks": len(train_y), "train_calibration_with_masks": len(cal_y),
        "validation": validations,
        "test_candidate_prior_powers": test_powers,
        "test_candidates": {variant: score(models[variant], test_groups, prior, (exponent,))
                            for variant, exponent in test_powers.items()},
        "test": {"baseline": score(reference["model"], test_groups, prior, (0.0,)),
                 "selected": score(winner, test_groups, prior, (power,))},
    }
    assert not np.intersect1d(train_ids, cal_ids).size
    assert snapshots == {split: digest(DATA / f"{split}.csv") for split in snapshots}
    candidate = MODEL_ROOT / DATASET / "chat" / "chat_sparse.joblib"
    candidate.parent.mkdir(exist_ok=True)
    bundle = {"model": winner, "model_key": model_key, "variant": name, "prior": prior,
              "prior_power": power, "split_run_id": reference["split_run_id"],
              "feature_schema_hash": reference["feature_schema_hash"]}
    with NamedTemporaryFile(dir=candidate.parent, suffix=".joblib", delete=False) as file:
        pending = Path(file.name)
    try:
        joblib.dump(bundle, pending, compress=3)
        pending.replace(candidate)
    finally:
        pending.unlink(missing_ok=True)
    results["bundle_sha256"] = digest(candidate)
    (OUT / "benchmark.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(name, power, results["test"], flush=True)


if __name__ == "__main__":
    main()
