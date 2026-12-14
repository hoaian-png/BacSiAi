"""Xếp lại các ca nhánh C có 2–4 triệu chứng thuộc từ điển tiếng Việt."""

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from ung_dung.cau_hinh import MODEL_DIR

PROFILE_PATH = MODEL_DIR / "disease_symptom_extensive" / "symptom_rank_profiles.npz"


@dataclass(frozen=True)
class SymptomRankProfile:
    postings: np.ndarray
    labels: np.ndarray
    weights: np.ndarray
    dictionary_mask: np.ndarray
    strength: float

    def rerank(self, features: np.ndarray, original: np.ndarray) -> np.ndarray:
        """Nội suy điểm gốc với số phiếu Train của đúng tổ hợp quan sát."""
        columns = np.flatnonzero(features)
        if not 2 <= columns.size <= 4 or not self.dictionary_mask[columns].all():
            return original
        bits = np.bitwise_and.reduce(self.postings[columns], axis=0)
        matches = np.unpackbits(bits, count=self.labels.size).astype(bool)
        counts = np.bincount(self.labels[matches], weights=self.weights[columns.size - 2, matches],
                             minlength=original.size)
        support = counts.sum()
        return (counts + self.strength * original) / (support + self.strength) if support else original


@lru_cache(maxsize=2)
def _read_profile(path: Path, run_id: str, split_run_id: str, schema_hash: str,
                  feature_count: int, class_count: int) -> SymptomRankProfile | None:
    if not path.is_file():
        return None
    with np.load(path, allow_pickle=False) as data:
        if (data["run_id"].item(), data["split_run_id"].item(), data["feature_schema_hash"].item()) != (
            run_id, split_run_id, schema_hash
        ):
            return None
        model_path = MODEL_DIR / "disease_symptom_extensive" / "naive_bayes.joblib"
        if hashlib.sha256(model_path.read_bytes()).hexdigest() != data["model_sha256"].item():
            return None
        postings, labels = data["postings"], data["labels"]
        weights, mask = data["dictionary_weights"], data["dictionary_mask"].astype(bool)
        strength = float(data["strength"].item())
    if (postings.shape != (feature_count, (labels.size + 7) // 8)
            or weights.shape != (3, labels.size) or mask.shape != (feature_count,)
            or labels.size == 0 or np.any(labels >= class_count) or not np.isfinite(strength) or strength <= 0):
        return None
    return SymptomRankProfile(postings, labels, weights, mask, strength)


def rerank_tabular(bundle: dict, features: np.ndarray, original: np.ndarray) -> np.ndarray:
    """Giới hạn hồ sơ vào bundle Naive Bayes chính thức đã dùng trên Validation."""
    if (bundle.get("dataset") != "disease_symptom_extensive" or bundle.get("model_key") != "naive_bayes"
            or bundle.get("sparse_training_run_id")):
        return original
    profile = _read_profile(PROFILE_PATH, bundle.get("run_id"), bundle.get("split_run_id"),
                            bundle.get("feature_schema_hash"), features.size, original.size)
    return profile.rerank(features, original) if profile is not None else original
