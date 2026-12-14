"""Chọn cấu hình gộp phân bố cho các câu đủ điều kiện trả lời của nhánh C."""
import hashlib
import json
import sys
from pathlib import Path

import joblib
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "01_ma_nguon" / "Code"))
from huan_luyen.huan_luyen_nhanh_c_thua import DATA, DATASET, MODEL_ROOT, restrict_columns, load_split, symptom_masks
from ung_dung.tu_dien_benh_hoc import TABULAR_SYMPTOM_ALIASES

OUT = Path("09_ket_qua/nghiem_thu_nhanh_c_xep_hang_20261214")
SPARSE_DIR = Path("09_ket_qua/nghiem_thu_nhanh_c_thua_20261214/tu_dien")
SEED = 20261214
SECONDARIES = ("bernoulli_sparse", "logistic_regression", "linear_svc", "random_forest")
GRID = (("official", 0.0, False),) + tuple(
    (key, weight, geometric)
    for key in SECONDARIES
    for weight in (.15, .30, .50, .70)
    for geometric in (False, True)
)


def pool(base, alternative, weight, geometric):
    if not geometric:
        return (1.0 - weight) * base + weight * alternative
    combined = np.maximum(base, 1e-12) ** (1.0 - weight) * np.maximum(alternative, 1e-12) ** weight
    return combined / combined.sum(axis=-1, keepdims=True)


def config_id(config):
    return ":".join(map(str, config))


def evaluate(bundles, matrix, labels, mask, grid, seed):
    result = {config_id(cfg): {"n": 0, "n_direct": 0, "top1_direct": 0, "top3": 0} for cfg in grid}
    matrix = restrict_columns(matrix, mask)
    for _, rows, vectors in symptom_masks(matrix, seed):
        for start in range(0, len(rows), 1024):
            stop = min(start + 1024, len(rows))
            batch = vectors[start:stop].toarray()
            expected = labels[rows[start:stop]]
            original = bundles["official"]["model"].predict_proba(batch)
            direct = original.max(axis=1) >= .05
            secondary_probs = {
                key: bundles[key]["model"].predict_proba(batch[direct])
                for key in {c[0] for c in grid} - {"official"} if direct.any()
            }
            for config in grid:
                key, weight, geometric = config
                scores = original.copy()
                if key in secondary_probs:
                    scores[direct] = pool(original[direct], secondary_probs[key], weight, geometric)
                target = scores[np.arange(len(expected)), expected, None]
                preceding = np.arange(scores.shape[1]) < expected[:, None]
                rank = ((scores > target) | ((scores == target) & preceding)).sum(axis=1)
                score = result[config_id(config)]
                score["n"] += len(expected)
                score["n_direct"] += int(direct.sum())
                score["top1_direct"] += int(((rank == 0) & direct).sum())
                score["top3"] += int((rank < 3).sum())
    return result


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    sparse_manifest = json.loads((SPARSE_DIR / "huan_luyen.json").read_text(encoding="utf-8"))
    paths = {key: MODEL_ROOT / DATASET / f"{key}.joblib" for key in SECONDARIES if key != "bernoulli_sparse"}
    paths["official"] = MODEL_ROOT / DATASET / "naive_bayes.joblib"
    paths["bernoulli_sparse"] = Path(sparse_manifest["candidate_path"])
    assert sha256(paths["bernoulli_sparse"]) == sparse_manifest["candidate_sha256"]
    bundles = {key: joblib.load(path) for key, path in paths.items()}
    base = bundles["official"]
    columns = base["feature_cols"]
    encoder = base["label_encoder"]
    for bundle in bundles.values():
        assert bundle["feature_cols"] == columns
        assert np.array_equal(bundle["label_encoder"].classes_, encoder.classes_)
        assert np.array_equal(bundle["model"].classes_, np.arange(len(encoder.classes_)))
        assert bundle["split_run_id"] == base["split_run_id"]
    snapshots = {split: sha256(DATA / f"{split}.csv") for split in ("train", "val", "test")}
    supported = set(base["supported_feature_cols"])
    all_columns = np.asarray([c in supported for c in columns], dtype=np.float32)
    dictionary = np.asarray([c in supported and c in TABULAR_SYMPTOM_ALIASES for c in columns], dtype=np.float32)
    val, val_labels = load_split("val", columns)
    y_val = encoder.transform(val_labels)
    val_dict = evaluate(bundles, val, y_val, dictionary, GRID, SEED + 1)
    val_all = evaluate(bundles, val, y_val, all_columns, GRID, SEED + 1)
    official = config_id(GRID[0])
    shortlist = [
        cfg for cfg in GRID[1:]
        if val_dict[config_id(cfg)]["top1_direct"] > val_dict[official]["top1_direct"]
        and val_all[config_id(cfg)]["top1_direct"] >= val_all[official]["top1_direct"]
    ]
    selected = max(shortlist, key=lambda cfg: (
        val_dict[config_id(cfg)]["top1_direct"], val_dict[config_id(cfg)]["top3"],
        val_all[config_id(cfg)]["top1_direct"],
    ), default=GRID[0])
    print("validation", official, val_dict[official], val_all[official], flush=True)
    print("validation", selected, val_dict[config_id(selected)], val_all[config_id(selected)], flush=True)
    test, test_labels = load_split("test", columns)
    y_test = encoder.transform(test_labels)
    comparison_grid = tuple(dict.fromkeys((GRID[0], selected)))
    benchmark = {
        "selected": selected, "val_dictionary": val_dict, "val_all": val_all,
        "test_dictionary": evaluate(bundles, test, y_test, dictionary, comparison_grid, SEED + 2),
        "test_all": evaluate(bundles, test, y_test, all_columns, comparison_grid, SEED + 2),
        "data_sha256": snapshots,
        "bundles": {name: {"path": path.as_posix(), "sha256": sha256(path)} for name, path in paths.items()},
    }
    assert snapshots == {split: sha256(DATA / f"{split}.csv") for split in snapshots}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "benchmark_gop_diem.json").write_text(json.dumps(benchmark, indent=2) + "\n", encoding="utf-8")
    print("test", benchmark["test_dictionary"], benchmark["test_all"], flush=True)


if __name__ == "__main__":
    main()
