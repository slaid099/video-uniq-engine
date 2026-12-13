"""NumPy-only orthonormal block DCT used by the DCT pre-pass.

The transform is the orthonormal DCT-II matrix product on both spatial axes.
A single block matrix ``kron(D, D)`` turns one frame of blocks into one batched
matrix multiplication, which keeps the pre-pass streaming and avoids a SciPy
runtime dependency. Unit tests pin orthonormality, Parseval energy and the
exact inverse.
"""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import NDArray

__all__ = ["block_matrix", "dct_matrix", "hf_mask", "perturb_frame"]


def dct_matrix(size: int) -> NDArray[np.float32]:
    """Return the orthonormal 1-D DCT-II matrix of one block axis."""
    index = np.arange(size, dtype=np.float64)
    frequency = index[:, None]
    sample = index[None, :]
    matrix = np.cos(math.pi * (2 * sample + 1) * frequency / (2 * size))
    matrix = np.asarray(matrix * math.sqrt(2.0 / size), dtype=np.float64)
    matrix[0, :] = math.sqrt(1.0 / size)
    return np.asarray(matrix, dtype=np.float32)


def block_matrix(block_size: int) -> NDArray[np.float32]:
    """Return the 2-D block transform matrix for row-major block pixels."""
    matrix = np.kron(dct_matrix(block_size), dct_matrix(block_size))
    return np.asarray(matrix, dtype=np.float32)


def hf_mask(block_size: int, freq_threshold: float) -> NDArray[np.bool_]:
    """Return the high-frequency mask of one block.

    A coefficient ``(i, j)`` is perturbed when ``i + j >= 2 * thr`` with
    ``thr = max(1, int(4 * freq_threshold))``. The guard keeps the DC
    coefficient ``(0, 0)`` out of every mask, including tiny blocks.
    """
    threshold = max(1, int(4 * freq_threshold))
    rows = np.arange(block_size)[:, None]
    columns = np.arange(block_size)[None, :]
    return (rows + columns) >= 2 * threshold


def perturb_frame(
    frame: NDArray[np.float32],
    block_size: int,
    strength: float,
    freq_threshold: float,
    rng: np.random.Generator,
) -> NDArray[np.uint8]:
    """Perturb high-frequency block coefficients of one RGB frame.

    Args:
        frame: ``(height, width, channels)`` samples in ``0..255``.
        block_size: Square DCT block size.
        strength: Relative coefficient multiplier, drawn in ``0..0.3``.
        freq_threshold: Fraction selecting the high-frequency mask.
        rng: Seeded NumPy generator; one draw per block and masked coefficient.

    Returns:
        A clipped ``uint8`` frame of the same shape.
    """
    if strength <= 0.0:
        return np.asarray(frame, dtype=np.uint8)
    height, width, channels = frame.shape
    padded_height = math.ceil(height / block_size) * block_size
    padded_width = math.ceil(width / block_size) * block_size
    padded = np.zeros((padded_height, padded_width, channels), dtype=np.float32)
    padded[:height, :width] = frame
    blocks_h = padded_height // block_size
    blocks_w = padded_width // block_size
    blocked = padded.reshape(blocks_h, block_size, blocks_w, block_size, channels)
    blocked = blocked.transpose(0, 2, 1, 3, 4).reshape(-1, block_size**2, channels)
    matrix = block_matrix(block_size)
    coefficients = _transform(blocked, matrix, inverse=False)
    indices = np.flatnonzero(hf_mask(block_size, freq_threshold).ravel())
    factors = 1.0 + rng.uniform(-strength, strength, size=(len(blocked), len(indices)))
    coefficients[:, indices, :] = coefficients[:, indices, :] * factors[:, :, None]
    restored = _transform(coefficients, matrix, inverse=True)
    restored = restored.reshape(blocks_h, blocks_w, block_size, block_size, channels)
    restored = restored.transpose(0, 2, 1, 3, 4).reshape(padded_height, padded_width, channels)
    return np.asarray(np.clip(restored[:height, :width], 0, 255), dtype=np.uint8)


def _transform(
    blocks: NDArray[np.float32],
    matrix: NDArray[np.float32],
    *,
    inverse: bool,
) -> NDArray[np.float32]:
    """Apply one batched block transform to ``(blocks, pixels, channels)``."""
    operator = matrix.T if inverse else matrix
    flat = blocks.transpose(1, 0, 2).reshape(matrix.shape[0], -1)
    transformed = operator @ flat
    shaped = transformed.reshape(matrix.shape[0], -1, blocks.shape[2]).transpose(1, 0, 2)
    return np.asarray(shaped, dtype=np.float32)
