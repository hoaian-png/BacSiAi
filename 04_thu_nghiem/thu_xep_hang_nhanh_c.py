"""Đánh giá xếp hạng theo tổ hợp ở nhánh C, fit chỉ mục từ Train."""
import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "01_ma_nguon" / "Code"))
from huan_luyen.huan_luyen_nhanh_c_thua import DATA, DATASET, MODEL_ROOT, restrict_columns, load_split, symptom_masks
from ung_dung.tu_dien_benh_hoc import TABULAR_SYMPTOM_ALIASES

OUT = Path("09_ket_qua/nghiem_thu_nhanh_c_xep_hang_20261214")
SEED = 20261214
STRENGTHS = (1., 4., 16., 64., 256.)
MODEL_PATH = MODEL_ROOT / DATASET / "naive_bayes.joblib"


@dataclass(frozen=True)
class SymptomEvidence:
    postings: np.ndarray
    labels: np.ndarray
    n_classes: int

    def support(self, columns, weights=None):
        bits = np.bitwise_and.reduce(self.postings[list(columns)], axis=0)
        matched = np.unpackbits(bits, count=self.labels.size).astype(bool)
        row_weights = None if weights is None else weights[matched]
        return np.bincount(self.labels[matched], weights=row_weights, minlength=self.n_classes)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evaluate(bundle, evidence, phase, mask, strengths, fit_weights=None, active_mask=None):
    columns = bundle["feature_cols"]
    matrix, labels = load_split(phase, columns)
    matrix = restrict_columns(matrix, mask)
    y = bundle["label_encoder"].transform(labels)
    result = {name: {} for name in ("official", *(str(v) for v in strengths))}

    @lru_cache(maxsize=16384)
    def support(indices):
        weights = fit_weights[len(indices) - 2] if fit_weights is not None else None
        return evidence.support(indices, weights)

    for size, rows, vectors in symptom_masks(matrix, SEED + (1 if phase == "val" else 2)):
        for values in result.values():
            values[size] = {"n": len(rows), "top1": 0, "top3": 0, "n_direct": 0, "top1_direct": 0}
        for start in range(0, len(rows), 512):
            stop = min(start + 512, len(rows))
            batch = vectors[start:stop]
            truth = y[rows[start:stop]]
            base = bundle["model"].predict_proba(batch)
            counts = np.stack([
                support(tuple(sorted(batch.indices[batch.indptr[i]:batch.indptr[i + 1]])))
                for i in range(batch.shape[0])
            ])
            direct = base.max(axis=1) >= .05
            routed = direct if active_mask is None else (
                direct & active_mask[batch.indices].reshape(batch.shape[0], size).all(axis=1)
            )
            denom = counts.sum(axis=1, keepdims=True)
            models = {"official": base}
            models.update({
                str(v): np.where(routed[:, None], (counts + v * base) / (denom + v), base)
                for v in strengths
            })
            for name, probabilities in models.items():
                target = probabilities[np.arange(len(truth)), truth, None]
                preceding = np.arange(probabilities.shape[1]) < truth[:, None]
                rank = ((probabilities > target) | ((probabilities == target) & preceding)).sum(axis=1)
                first = rank == 0
                score = result[name][size]
                score["top1"] += int(first.sum())
                score["top3"] += int((rank < 3).sum())
                score["n_direct"] += int(direct.sum())
                score["top1_direct"] += int((first & direct).sum())

    for name, values in result.items():
        values["total"] = {
            key: sum(values[k][key] for k in (2, 3, 4)) for key in values[2]
        }
        print(phase, name, values["total"], flush=True)
    return result


def inverse_observation_weights(train, mask):
    """Bù xác suất thấp hơn khi một tập con được rút từ dòng có nhiều cột dương."""
    counts = np.asarray(train @ mask, dtype=np.float64)
    combinations = np.ones(len(counts), dtype=np.float64)
    weights = []
    for k in range(1, 5):
        combinations *= (counts - k + 1) / k
        if k >= 2:
            eligible = counts >= k
            values = np.zeros(len(counts), dtype=np.float64)
            values[eligible] = 1 / combinations[eligible]
            values[eligible] /= values[eligible].mean()
            weights.append(values.astype(np.float32))
    return np.stack(weights)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inverse-visibility", action="store_true")
    parser.add_argument("--dictionary-route", action="store_true")
    args = parser.parse_args()
    if args.dictionary_route and not args.inverse_visibility:
        parser.error("--dictionary-route cần --inverse-visibility")
    OUT.mkdir(parents=True, exist_ok=True)
    bundle = joblib.load(MODEL_PATH)
    columns = bundle["feature_cols"]
    train, labels = load_split("train", columns)
    encoded = bundle["label_encoder"].transform(labels).astype(np.uint16)
    n_classes = len(bundle["label_encoder"].classes_)
    postings = np.packbits(train.toarray().T.astype(bool), axis=1)
    index = SymptomEvidence(postings, encoded, n_classes)
    supported = set(bundle["supported_feature_cols"])
    dictionary_mask = np.asarray([c in supported and c in TABULAR_SYMPTOM_ALIASES for c in columns], dtype=np.float32)
    all_mask = np.asarray([c in supported for c in columns], dtype=np.float32)

    dictionary_weights = inverse_observation_weights(train, dictionary_mask) if args.inverse_visibility else None
    all_weights = dictionary_weights if args.dictionary_route else (
        inverse_observation_weights(train, all_mask) if args.inverse_visibility else None
    )
    all_route = dictionary_mask.astype(bool) if args.dictionary_route else None
    val_alias = evaluate(bundle, index, "val", dictionary_mask, STRENGTHS, dictionary_weights)
    val_all = evaluate(bundle, index, "val", all_mask, STRENGTHS, all_weights, all_route)
    suffix = "_weighted_route" if args.dictionary_route else "_weighted" if args.inverse_visibility else ""
    viable = [
        value for value in STRENGTHS
        if val_alias[str(value)]["total"]["top1_direct"] > val_alias["official"]["total"]["top1_direct"]
        and (args.dictionary_route or val_all[str(value)]["total"]["top1_direct"] >= val_all["official"]["total"]["top1_direct"])
    ]
    chosen = max(viable, key=lambda value: (
        val_alias[str(value)]["total"]["top1_direct"], val_alias[str(value)]["total"]["top3"]
    ), default=None)
    if chosen is None:
        print("No better eligible validation result", flush=True)
        strengths = ()
    else:
        strengths = (chosen,)
        extra = {} if dictionary_weights is None else {
            "dictionary_weights": dictionary_weights, "all_weights": all_weights, "dictionary_mask": dictionary_mask,
        }
        np.savez_compressed(
            OUT / f"ho_so_xep_hang{suffix}.npz", postings=postings, labels=encoded, strength=chosen,
            model_sha256=digest(MODEL_PATH), run_id=bundle["run_id"], split_run_id=bundle["split_run_id"],
            feature_schema_hash=bundle["feature_schema_hash"], **extra,
        )
    results = {
        "selected_strength": chosen, "fit_rows": train.shape[0], "classes": n_classes,
        "data_sha256": {split: digest(DATA / f"{split}.csv") for split in ("train", "val", "test")},
        "official_sha256": digest(MODEL_PATH), "dictionary_features": int(dictionary_mask.sum()),
        "validation_dictionary": val_alias, "validation_all": val_all,
        "test_dictionary": evaluate(bundle, index, "test", dictionary_mask, strengths, dictionary_weights),
        "test_all": evaluate(bundle, index, "test", all_mask, strengths, all_weights, all_route),
    }
    (OUT / f"benchmark_xep_hang{suffix}.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
