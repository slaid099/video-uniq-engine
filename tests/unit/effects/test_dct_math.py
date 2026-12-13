"""Unit tests for the NumPy-only block DCT and its high-frequency mask."""

from __future__ import annotations

import numpy as np

from video_uniq_engine.effects.dct_math import (
    block_matrix,
    dct_matrix,
    hf_mask,
    perturb_frame,
)


def test_dct_matrix_is_orthonormal() -> None:
    """The 1-D DCT-II matrix is orthogonal and unit-norm on every row."""
    matrix = dct_matrix(8).astype(np.float64)

    assert np.allclose(matrix @ matrix.T, np.eye(8), atol=1e-6)
    assert np.allclose(np.linalg.norm(matrix, axis=1), 1.0, atol=1e-6)


def test_block_matrix_is_the_kron_product_of_one_axis() -> None:
    """Row-major block pixels are transformed by ``kron(D, D)``."""
    one_axis = dct_matrix(4)
    assert np.allclose(block_matrix(4), np.kron(one_axis, one_axis))


def test_hf_mask_selects_the_donor_diagonal_and_keeps_dc_out() -> None:
    """``i + j >= 2 * max(1, int(4 * threshold))`` is the whole mask rule."""
    mask = hf_mask(8, 0.5)

    threshold = 2
    rows, columns = np.indices((8, 8))
    assert np.array_equal(mask, (rows + columns) >= 2 * threshold)
    assert mask[0, 0] is np.False_
    assert mask[1, 2] is np.False_
    assert mask[2, 2] is np.True_


def test_hf_mask_guards_tiny_blocks_against_the_dc_coefficient() -> None:
    """The ``max(1, ...)`` guard keeps DC untouched even on a 2x2 block."""
    mask = hf_mask(2, 0.3)

    assert mask.tolist() == [[False, False], [False, True]]


def test_zero_strength_returns_the_frame_unchanged() -> None:
    """A zero strength is a byte-identical passthrough."""
    frame = np.arange(4 * 5 * 3, dtype=np.float32).reshape(4, 5, 3) % 256

    result = perturb_frame(frame, 4, 0.0, 0.5, np.random.default_rng(1))

    assert result.dtype == np.uint8
    assert np.array_equal(result, frame.astype(np.uint8))


def test_perturb_frame_changes_high_frequencies_deterministically() -> None:
    """Seeded draws replay exactly and a strong strength changes the image."""
    rows = np.arange(48, dtype=np.float32)[:, None]
    columns = np.arange(64, dtype=np.float32)[None, :]
    frame = np.stack(
        (
            (rows * 3 + columns * 2) % 256,
            (rows * 5 + columns) % 256,
            (rows + columns * 7) % 256,
        ),
        axis=-1,
    )

    first = perturb_frame(frame, 8, 0.3, 0.5, np.random.default_rng(3))
    second = perturb_frame(frame, 8, 0.3, 0.5, np.random.default_rng(3))
    other = perturb_frame(frame, 8, 0.3, 0.5, np.random.default_rng(4))

    assert first.shape == frame.shape
    assert first.dtype == np.uint8
    assert np.array_equal(first, second)
    assert not np.array_equal(first, other)
    assert float(np.abs(first.astype(np.float32) - frame).mean()) > 0.5


def test_perturb_frame_accepts_dimensions_that_are_not_block_multiples() -> None:
    """Padding is internal; the returned frame keeps the original shape."""
    frame = np.full((13, 21, 3), 120.0, dtype=np.float32)

    result = perturb_frame(frame, 8, 0.2, 0.5, np.random.default_rng(9))

    assert result.shape == (13, 21, 3)
    assert result.dtype == np.uint8
