import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

data = Path("02_du_lieu/02_da_xu_ly/nhom_tabular/disease_symptom_extensive")
models = Path("03_mo_hinh/disease_symptom_extensive")
out = Path("09_ket_qua/nghiem_thu_nhanh_c_20261214")
out.mkdir(exist_ok=True)
results = {}
for split in ("val", "test"):
    path = data / f"{split}.csv"
    df = pd.read_csv(path)
    reference = joblib.load(models / "naive_bayes.joblib")
    columns = reference["feature_cols"]
    supported = set(reference["supported_feature_cols"])
    X = df[columns].to_numpy(dtype=np.float32, copy=True)
    X[:, [i for i, col in enumerate(columns) if col not in supported]] = 0
    rng = np.random.default_rng(20261214)
    packs = {}
    for k in (2, 3, 4):
        # The same masks and eligible rows are used for every model.
        eligible = np.flatnonzero(X.sum(axis=1) >= k)
        masked = np.zeros((len(eligible), len(columns)), dtype=np.float32)
        for i, row in enumerate(X[eligible]):
            masked[i, rng.choice(np.flatnonzero(row), k, replace=False)] = 1
        packs[k] = (masked, df.iloc[eligible].label.astype(str).to_numpy())
    results[split] = dict(rows=len(df), sha256=hashlib.sha256(path.read_bytes()).hexdigest(), models={})
    for key in ("random_forest", "linear_svc", "logistic_regression", "naive_bayes", "xgboost"):
        bundle = joblib.load(models / f"{key}.joblib")
        classifier, encoder = bundle["model"], bundle["label_encoder"]
        assert bundle["feature_cols"] == columns
        scores = {}
        prob = classifier.predict_proba(np.concatenate([x for x, _ in packs.values()]))
        start = 0
        for k, (features, labels) in packs.items():
            y = encoder.transform(labels)
            top3 = np.argsort(-prob[start:start + len(y)], axis=1, kind="stable")[:, :3]
            start += len(y)
            scores[k] = dict(n=len(y), top1=int((top3[:, 0] == y).sum()),
                             top3=int((top3 == y[:, None]).any(axis=1).sum()))
        scores["total"] = {m: sum(row[m] for row in scores.values()) for m in ("n", "top1", "top3")}
        results[split]["models"][key] = scores
        print(split, key, scores["total"], flush=True)
    (out / "benchmark_sparse.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf8")
