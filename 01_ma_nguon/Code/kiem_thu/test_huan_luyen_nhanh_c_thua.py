from pathlib import Path
import sys

import numpy as np
from scipy.sparse import csr_matrix

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from huan_luyen.huan_luyen_nhanh_c_thua import symptom_masks


def test_sparse_augmentation_keeps_only_original_positive_columns():
    original = np.array([
        [1, 1, 0, 0, 0],
        [0, 1, 1, 1, 0],
        [1, 1, 0, 1, 1],
        [0, 0, 1, 0, 0],
    ])
    matrix = csr_matrix(original)
    first = list(symptom_masks(matrix, 14))
    for (k, rows, masked), (_, repeated_rows, repeated) in zip(first, symptom_masks(matrix, 14)):
        assert rows.tolist() == list(range(k - 2, 3))
        assert np.array_equal(rows, repeated_rows)
        assert np.array_equal(masked.toarray(), repeated.toarray())
        assert np.all(masked.getnnz(axis=1) == k)
        assert np.all(masked.toarray() <= original[rows])
    assert np.array_equal(matrix.toarray(), original)


def test_sparse_augmentation_skips_rows_with_insufficient_evidence():
    matrix = csr_matrix([[0, 1, 0, 0]])
    assert all(masked.shape == (0, 4) and rows.size == 0
               for _, rows, masked in symptom_masks(matrix, 14))
