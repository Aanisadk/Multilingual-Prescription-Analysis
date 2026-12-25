"""Portable HOG-SVM inference, with data-only NumPy weights and no pickle."""

import hashlib
from io import BytesIO
from functools import lru_cache
from pathlib import Path
import numpy as np


def extract_hog(x):
    pix = x[0]
    gy, gx = np.gradient(pix)
    mag = np.hypot(gx, gy)
    a = (np.arctan2(gy, gx) % np.pi) * (9 / np.pi)
    grids = []
    for cell in (8, 16):
        hy, wx = pix.shape
        q = np.arange(9, dtype=np.float32)
        delta = np.abs((a[:, :, None] - q + 4.5) % 9 - 4.5)
        votes = np.maximum(1 - delta, 0) * mag[:, :, None]
        h = votes.reshape(hy // cell, cell, wx // cell, cell, 9).sum((1, 3))
        b = np.concatenate([h[:-1, :-1], h[:-1, 1:], h[1:, :-1], h[1:, 1:]], axis=-1)
        b /= np.sqrt((b * b).sum(-1, keepdims=True) + 1e-3)
        b = b.clip(0, 0.22)
        b /= np.sqrt((b * b).sum(-1, keepdims=True) + 1e-3)
        grids.append(b.ravel() / np.sqrt((b * b).sum() + 1e-3))
    return np.concatenate(grids)


@lru_cache(maxsize=1)
def load_model(path):
    # The repository ships the baseline in two pieces. Local training exports one NPZ.
    if not Path(path).is_file():
        weights = BytesIO()
        for suffix in (".part1", ".part2"):
            with open(str(path) + suffix, "rb") as part:
                weights.write(part.read())
        digest = hashlib.sha256(weights.getbuffer()).hexdigest()
        if digest != "48350a1fec6d327f17b6a29107614b911dca466e2035ee025adda557f6ed98ee":
            raise ValueError("Incomplete SVM weights. Download both model parts again.")
        weights.seek(0)
        path = weights

    with np.load(path, allow_pickle=False) as f:
        sv = f["support_vectors"].astype(np.float32)
        n = f["n_support"].astype(np.int32)
        dual = f["dual_coef"].astype(np.float64)
        intercept = f["intercept"].astype(np.float64)
        gamma = float(f["gamma"].item())
        labels = f["labels"].tolist()
        classes = f["classes"]
        names = (
            [str(labels[int(i)]) for i in classes]
            if np.issubdtype(classes.dtype, np.integer)
            else [str(i) for i in classes]
        )
    c = len(n)
    if (
        c < 2
        or c != len(names)
        or int(n.sum()) != len(sv)
        or dual.shape != (c - 1, len(sv))
        or intercept.shape != (c * (c - 1) // 2,)
    ):
        raise ValueError("The packaged classifier has incompatible dimensions.")
    return sv, n, dual, intercept, gamma, names


def ovo_votes(feature, sv, n, dual, intercept, gamma):
    x = np.asarray(feature, dtype=np.float32)
    distance = np.sum(sv * sv, axis=1) + np.dot(x, x) - 2 * (sv @ x)
    kern = np.exp(-gamma * np.maximum(distance, 0)).astype(np.float64)
    starts = np.r_[0, np.cumsum(n)]
    votes = np.zeros(len(n), np.int32)
    total = np.zeros(len(n), np.float64)
    k = 0
    for i in range(len(n)):
        ii = slice(starts[i], starts[i + 1])
        for j in range(i + 1, len(n)):
            jj = slice(starts[j], starts[j + 1])
            margin = float(dual[j - 1, ii] @ kern[ii] + dual[i, jj] @ kern[jj] + intercept[k])
            votes[i if margin > 0 else j] += 1
            total[i] += margin
            total[j] -= margin
            k += 1
    return votes


def predict(image_tensor, path):
    sv, n, dual, intercept, gamma, names = load_model(str(Path(path).resolve()))
    feat = extract_hog(image_tensor)
    votes = ovo_votes(feat, sv, n, dual, intercept, gamma)
    order = np.argsort(-votes, kind="stable")[:3]
    return [(names[i], float(votes[i]) / (len(names) - 1)) for i in order]
