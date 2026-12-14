from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ung_dung.xep_hang_trieu_chung import SymptomRankProfile


@pytest.fixture
def profile():
    train = np.array([
        [1, 0, 0],
        [1, 1, 0],
        [0, 1, 1],
        [1, 1, 0],
    ], dtype=bool)
    return SymptomRankProfile(
        np.packbits(train.T, axis=1), np.array([0, 1, 0, 1]),
        np.ones((3, len(train))), np.array([True, True, False]), 1.0,
    )


def test_joint_evidence_requires_every_observed_column(profile):
    result = profile.rerank(np.array([1, 1, 0]), np.array([0.7, 0.3]))
    assert result == pytest.approx([0.7 / 3, 2.3 / 3])


@pytest.mark.parametrize("features", [[1, 0, 0], [0, 1, 1], [1, 0, 1]])
def test_unsupported_route_keeps_model_probabilities(profile, features):
    original = np.array([0.7, 0.3])
    assert profile.rerank(np.array(features), original) is original
