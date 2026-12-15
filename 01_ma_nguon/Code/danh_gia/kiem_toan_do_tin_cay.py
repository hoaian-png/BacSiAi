"""Đánh giá offline các bundle đã huấn luyện và thử hiệu chỉnh trên Validation."""

from collections import Counter
from hashlib import sha256
import json
import re
import unicodedata
from itertools import combinations

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.sparse import csr_matrix
from scipy.special import softmax
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import f1_score

from ung_dung.bo_nap_tai_nguyen import load_model_bundle
from ung_dung.bo_tra_loi_chatbot import (
    _tabular_context_scores,
    rerank_tabular,
)
from ung_dung.cau_hinh import APP_DATA_DIR, DATASETS, DATA_PROC_DIR, MODELS, RESULT_DIR
from ung_dung.mo_hinh_chat_bang import chat_probabilities, matching_chat_model


OUT = RESULT_DIR / "do_tin_cay_20261215"
SEED = 1215
SPLITS = ("train", "val", "test")


def write_json(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def text_key(value):
    normalized = unicodedata.normalize("NFKC", str(value)).casefold()
    return " ".join(re.findall(r"\w+", normalized))


def audit_data(frames):
    text = "text" in frames["train"]
    hashes = {}
    stats = {}
    for split, frame in frames.items():
        if text:
            keys = frame["text"].map(text_key)
        else:
            keys = pd.util.hash_pandas_object(frame.drop(columns="label"), index=False)
        labels_per_key = frame.groupby(keys)["label"].nunique()
        sizes = frame["label"].value_counts()
        hashes[split] = set(keys)
        stats[split] = {
            "rows": len(frame), "duplicate_rows": int(keys.duplicated().sum()),
            "conflicting_keys": int((labels_per_key > 1).sum()),
            "min_per_class": int(sizes.min()), "max_per_class": int(sizes.max()),
            "class_counts": {str(k): int(n) for k, n in sizes.items()},
        }
    overlaps = {f"{a}/{b}": len(hashes[a] & hashes[b]) for a, b in combinations(SPLITS, 2)}
    for a, b in combinations(SPLITS, 2):
        left, right = frames[a], frames[b]
        if text:
            vectorizer = TfidfVectorizer(analyzer="char", ngram_range=(3, 5))
            both = vectorizer.fit_transform(pd.concat([left["text"], right["text"]]).map(text_key))
            sim = (both[:len(left)] @ both[len(left):].T).toarray()
            flagged = np.argwhere(sim >= .85)
            stats[f"{a}/{b}"] = {
                "max_char_similarity": float(sim.max()),
                "pairs_ge_085": len(flagged),
                "different_label_pairs_ge_085": sum(
                    bool(left.iloc[i]["label"] != right.iloc[j]["label"]) for i, j in flagged
                ),
            }
    if not text:
        stats["zero_positive_train_features"] = frames["train"].drop(columns="label").sum().loc[lambda s: s == 0].index.tolist()
        stats["tabular_near_sample"] = tabular_near_sample(frames)
    stats["cross_split_exact_keys"] = overlaps
    return stats


def tabular_near_sample(frames):
    """Tìm vector gần trùng bằng Jaccard trên các lô nhỏ của ma trận thưa."""
    matrices = {name: csr_matrix(frame.drop(columns="label").to_numpy(dtype=np.float32))
                for name, frame in frames.items()}
    result = {}
    rng = np.random.default_rng(SEED)
    for left, right in combinations(SPLITS, 2):
        ref, query = matrices[left], matrices[right]
        ref_count = ref.getnnz(axis=1)
        chosen = rng.choice(query.shape[0], min(600, query.shape[0]), replace=False)
        query = query[chosen]
        query_count = query.getnnz(axis=1)
        pairs = same_label = 0
        matched_queries = set()
        ref_labels = frames[left]["label"].to_numpy()
        query_labels = frames[right]["label"].to_numpy()[chosen]
        for start in range(0, len(chosen), 32):
            intersections = (query[start:start + 32] @ ref.T).tocoo()
            rows = intersections.row + start
            columns = intersections.col
            jaccard = intersections.data / (query_count[rows] + ref_count[columns] - intersections.data)
            strong = jaccard >= .90
            pairs += int(strong.sum())
            matched_queries.update(rows[strong])
            same_label += int((query_labels[rows[strong]] == ref_labels[columns[strong]]).sum())
        result[f"{left}/{right}"] = {
            "query_n": len(chosen), "reference_n": ref.shape[0], "jaccard_threshold": .90,
            "queries_with_candidate": len(matched_queries), "candidate_pairs": pairs,
            "candidate_pairs_different_label": pairs - same_label,
        }
    return result


def wilson(correct, count):
    if not count:
        return None
    z = 1.959963984540054
    p = correct / count
    midpoint = (p + z * z / (2 * count)) / (1 + z * z / count)
    width = z * np.sqrt((p * (1 - p) + z * z / (4 * count)) / count) / (1 + z * z / count)
    return [float(midpoint - width), float(midpoint + width)]


def metrics(probs, labels):
    pred = probs.argmax(axis=1)
    score = probs.max(axis=1)
    correct = pred == labels
    actual = probs[np.arange(len(labels)), labels]
    bins = []
    for i in range(10):
        subset = np.minimum((score * 10).astype(int), 9) == i
        n = int(subset.sum())
        bins.append({"lower": i / 10, "count": n, "score": float(score[subset].mean()) if n else None,
                     "accuracy": float(correct[subset].mean()) if n else None})
    top3 = np.argsort(-probs, axis=1, kind="stable")[:, :3]
    return {
        "n": len(labels), "accuracy": float(correct.mean()), "accuracy_ci95": wilson(correct.sum(), len(labels)),
        "top3": float(np.any(top3 == labels[:, None], axis=1).mean()),
        "macro_f1_on_observed_labels": f1_score(labels, pred, labels=np.unique(labels), average="macro", zero_division=0),
        "mean_score": float(score.mean()),
        "log_loss": float(-np.log(np.maximum(actual, np.finfo(float).eps)).mean()),
        "brier_multiclass": float(np.mean(np.square(probs).sum(axis=1) - 2 * actual + 1)),
        "ece_10": sum(b["count"] * abs(b["accuracy"] - b["score"]) for b in bins if b["count"]) / len(labels),
        "bins": bins,
    }


def apply_temperature(p, temperature):
    return softmax(np.log(np.maximum(p, np.finfo(float).eps)) / temperature, axis=1)


def fit_temperature(p, y):
    def objective(log_t):
        selected = apply_temperature(p, np.exp(log_t))[np.arange(len(y)), y]
        return -np.log(np.maximum(selected, np.finfo(float).eps)).mean()

    return float(np.exp(minimize_scalar(objective, bounds=(-2, 2), method="bounded").x))


def selective(p, labels, threshold, margin):
    best = np.sort(p, axis=1)[:, -2:]
    accepted = (best[:, 1] >= threshold) & ((best[:, 1] - best[:, 0]) >= margin)
    correct = int((p.argmax(axis=1)[accepted] == labels[accepted]).sum())
    n = int(accepted.sum())
    return {"direct": n, "ask": len(p) - n, "n": len(p), "coverage": n / len(p),
            "selective_accuracy": correct / n if n else None, "selective_ci95": wilson(correct, n)}


def compare(val, test, val_y, test_y, order):
    fit, dev = np.array_split(order, 2)
    t = fit_temperature(val[fit], val_y[fit])
    val_adjusted = apply_temperature(val[dev], t)
    baseline_dev = metrics(val[dev], val_y[dev])
    calibrated_dev = metrics(val_adjusted, val_y[dev])
    chosen = calibrated_dev["log_loss"] < baseline_dev["log_loss"] and calibrated_dev["ece_10"] < baseline_dev["ece_10"]
    ranking_scores = val_adjusted if chosen else val[dev]
    candidates = []
    for threshold in (.35, .45, .55, .60, .70, .80, .85, .90):
        for margin in (.025, .08, .10, .15):
            row = selective(ranking_scores, val_y[dev], threshold, margin)
            if row["coverage"] >= .60:
                candidates.append((row, threshold, margin))
    result = {
        "temperature": t, "calibration_selected_on_validation": chosen,
        "validation_fit_n": len(fit), "validation_policy_n": len(dev),
        "validation_before": baseline_dev, "validation_calibrated": calibrated_dev,
        "test_before": metrics(test, test_y),
        "test_calibrated": metrics(apply_temperature(test, t), test_y),
    }
    if candidates:
        row, threshold, margin = max(candidates, key=lambda item: (item[0]["selective_ci95"][0], item[0]["coverage"]))
        deployed_style = apply_temperature(test, t) if chosen else test
        result["offline_policy_candidate"] = {
            "min_score": threshold, "min_margin": margin,
            "validation": row, "test": selective(deployed_style, test_y, threshold, margin),
        }
    return result


def predict(bundle, data):
    model = bundle["model"]
    vectorizer = bundle["vectorizer"]
    if bundle["dataset_type"] == "text" and not bundle.get("uses_raw_text_pipeline"):
        data = vectorizer.transform(data)
    return np.concatenate([model.predict_proba(data[start:start + 1024])
                           for start in range(0, len(data) if isinstance(data, list) else data.shape[0], 1024)])


def mask_cases(matrix, count, seed):
    rng = np.random.default_rng(seed)
    pool = np.flatnonzero(np.count_nonzero(matrix, axis=1) >= 4)
    chosen = rng.choice(pool, min(600, len(pool)), replace=False)
    sparse = np.zeros_like(matrix[chosen])
    for row, index in enumerate(chosen):
        kept = rng.choice(np.flatnonzero(matrix[index]), count, replace=False)
        sparse[row, kept] = 1
    return chosen, sparse


def chat_stages(bundle, x, base):
    columns = np.asarray(bundle["feature_cols"])
    selected = matching_chat_model(bundle)
    without_prior = selected["model"].predict_proba(x) if selected else base
    with_prior = np.array([chat_probabilities(bundle, v[None, :]) for v in x]) if selected else base
    stages = {"classifier": base, "chat_model": without_prior, "training_prior": with_prior, "specialty": [], "deployed": []}
    for v, p in zip(x, with_prior):
        features = columns[v != 0].tolist()
        adjusted = _tabular_context_scores(bundle, p, features, "")
        stages["specialty"].append(adjusted)
        stages["deployed"].append(rerank_tabular(bundle, v, adjusted) if len(features) >= 4 and adjusted.max() >= .05 else adjusted)
    return {name: np.asarray(scores) for name, scores in stages.items()}


def paired_class_changes(reference, candidate, labels, label_names):
    before = reference.argmax(axis=1) == labels
    after = candidate.argmax(axis=1) == labels
    changes = {}
    for index in np.unique(labels):
        in_class = labels == index
        gained = int((in_class & ~before & after).sum())
        lost = int((in_class & before & ~after).sum())
        if gained or lost:
            changes[str(label_names[index])] = {"n": int(in_class.sum()), "gained": gained, "lost": lost}
    return changes


def plot_reliability(records):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    selections = [
        ("Symptom2Disease / LR", records["symptom2disease"]["logistic_regression"]["full"]),
        ("Symptom-to-Diagnosis / SVC", records["symptom_to_diagnosis"]["linear_svc"]["full"]),
        ("Bảng / NB chat / 4 cột", records["disease_symptom_extensive"]["chat_ablation"]["4"]["deployed"]),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 4.2), sharex=True, sharey=True, layout="constrained")
    for ax, (title, run) in zip(axes, selections):
        ax.plot([0, 1], [0, 1], color="#718096", linestyle=":")
        for key, color, label in [("test_before", "#075985", "Điểm gốc"),
                                  ("test_calibrated", "#971c52", "Thử hiệu chỉnh")]:
            result = run[key]
            bins = [b for b in result["bins"] if b["count"]]
            ax.scatter([b["score"] for b in bins], [b["accuracy"] for b in bins],
                       s=[14 + 160 * b["count"] / result["n"] for b in bins], color=color, alpha=.8,
                       label=f"{label} (ECE {result['ece_10']:.3f})")
        ax.set_title(f"{title}\nTest, n = {run['test_before']['n']}")
        ax.set(xlim=(0, 1.03), ylim=(0, 1.04), xlabel="Điểm trung bình của nhóm")
        ax.legend(loc="lower right", fontsize=7)
        ax.grid(alpha=.18)
    axes[0].set_ylabel("Tỷ lệ Top-1 đúng trong nhóm")
    fig.savefig(OUT / "reliability.png", dpi=160)
    plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    records, scope, audits = {}, {}, {}
    config = json.loads((RESULT_DIR / "ket_qua_ensemble_doi_chung.json").read_text(encoding="utf-8"))
    official = json.loads((RESULT_DIR / "manifest_run.json").read_text(encoding="utf-8"))
    external = APP_DATA_DIR / "vimedical_external_test.csv"
    external_keys = set(pd.read_csv(external)["Question"].map(text_key))
    for dataset, info in DATASETS.items():
        print(dataset, flush=True)
        directory = DATA_PROC_DIR / info["nhom"] / dataset
        paths = {split: directory / f"{split}.csv" for split in SPLITS}
        work_train = pd.read_csv(paths["train"])
        if dataset == "symptom2disease":
            backup = directory / "backup_truoc_bon_nhan_20261214"
            original = json.loads((backup / "split_manifest.json").read_text(encoding="utf-8"))
            if original["split_run_id"] != official["split_run_id"]:
                raise ValueError("Snapshot Train không khớp run chính thức")
            paths["train"] = backup / "train.csv"
        frames = {split: pd.read_csv(path) for split, path in paths.items()}
        audits[dataset] = audit_data(frames)
        audits[dataset]["sha256"] = {split: file_hash(path) for split, path in paths.items()}
        if info["loai"] == "text":
            audits[dataset]["working_train_rows"] = len(work_train)
            audits[dataset]["working_train_external_exact"] = len(set(work_train["text"].map(text_key)) & external_keys)
            if len(work_train) != len(frames["train"]):
                audits[dataset]["working_split_audit"] = audit_data({**frames, "train": work_train})
        bundles = {model: load_model_bundle(dataset, model) for model in MODELS}
        ref = bundles["naive_bayes"]
        if any(bundle["run_id"] != official["run_id"] or bundle["split_run_id"] != official["split_run_id"]
               for bundle in bundles.values()):
            raise ValueError(f"Bundle lệch phiên bản: {dataset}")
        scope[dataset] = {key: ref[key] for key in ("run_id", "split_run_id")}
        scope[dataset]["split_rows"] = {split: len(frame) for split, frame in frames.items()}
        scope[dataset]["num_classes"] = len(ref["label_encoder"].classes_)
        scope[dataset]["feature_count"] = len(ref["feature_cols"])
        y = {split: ref["label_encoder"].transform(frames[split]["label"]) for split in ("val", "test")}
        tabular = info["loai"] == "tabular"
        datasets = {split: frames[split][ref["feature_cols"]].to_numpy(dtype=np.float32) if tabular
                    else frames[split]["text"].tolist() for split in y}
        order = np.random.default_rng(SEED).permutation(len(y["val"]))
        weights = next(row["weights_selected_on_val"] for row in config if row["dataset"] == dataset)
        ensemble = {}
        records[dataset] = {}
        masked = {n: {split: mask_cases(x, n, SEED + i) for i, (split, x) in enumerate(datasets.items())}
                  for n in (2, 3, 4)} if tabular else {}
        for key, bundle in bundles.items():
            print(f"  {key}", flush=True)
            probabilities = {split: predict(bundle, x) for split, x in datasets.items()}
            records[dataset][key] = {"full": compare(probabilities["val"], probabilities["test"], y["val"], y["test"], order)}
            if weights.get(key, 0):
                for split, p in probabilities.items():
                    if split not in ensemble:
                        ensemble[split] = np.zeros_like(p, dtype=float)
                    ensemble[split] += weights[key] * p
            for n, split_data in masked.items():
                mask_y = {split: y[split][idx] for split, (idx, _) in split_data.items()}
                mask_p = {split: predict(bundle, x) for split, (_, x) in split_data.items()}
                mask_order = np.random.default_rng(SEED).permutation(len(mask_y["val"]))
                records[dataset][key][str(n)] = compare(mask_p["val"], mask_p["test"], mask_y["val"], mask_y["test"], mask_order)
                if key == "naive_bayes":
                    stages = {split: chat_stages(bundle, x, mask_p[split]) for split, (_, x) in split_data.items()}
                    ablation = {
                        stage: compare(stages["val"][stage], stages["test"][stage], mask_y["val"], mask_y["test"], mask_order)
                        for stage in stages["val"]
                    }
                    labels = bundle["label_encoder"].classes_
                    ablation["paired_classes_test"] = paired_class_changes(
                        stages["test"]["classifier"], stages["test"]["deployed"], mask_y["test"], labels,
                    )
                    ablation["deployed_85pct_policy"] = {
                        split: selective(p["deployed"], mask_y[split], .85 if n >= 4 else 1.01, .025)
                        for split, p in stages.items()
                    }
                    records[dataset].setdefault("chat_ablation", {})[str(n)] = ablation
        records[dataset]["ensemble_weights"] = weights
        records[dataset]["ensemble"] = {"full": compare(ensemble["val"], ensemble["test"], y["val"], y["test"], order)}
    write_json(OUT / "pham_vi_bundle.json", scope)
    write_json(OUT / "du_lieu.json", {"external_sha256": file_hash(external), "datasets": audits})
    write_json(OUT / "calibration.json", records)
    plot_reliability(records)


if __name__ == "__main__":
    main()
