"""CPU inference for one manually cropped word. Used only by ML lab."""

from functools import lru_cache
from pathlib import Path
import json
import hashlib

import numpy as np
from medname_runtime import crop_has_ink, preprocess_image

MODEL = Path(__file__).resolve().parent / "model" / "cnn"


def metrics():
    return json.loads((MODEL / "metrics.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load():
    try:
        import onnxruntime as ort
    except (ImportError, OSError) as exc:
        raise RuntimeError(
            "CNN runtime unavailable. Try Setup-Windows.cmd or select HOG + SVM."
        ) from exc
    info = metrics()
    labels_file = MODEL / "labels.json"
    model_file = MODEL / "word_reader.onnx"
    for file, key in [(labels_file, "labels_sha256"), (model_file, "onnx_sha256")]:
        if hashlib.sha256(file.read_bytes()).hexdigest() != info[key]:
            raise ValueError("The model and labels must be from the same training run.")
    labels = json.loads(labels_file.read_text(encoding="utf-8"))
    if len(labels) != 78 or len(set(labels)) != 78:
        raise ValueError("Expected 78 different names.")
    settings = ort.SessionOptions()
    settings.intra_op_num_threads = 2
    settings.inter_op_num_threads = 1
    run = ort.InferenceSession(
        str(model_file), sess_options=settings, providers=["CPUExecutionProvider"]
    )
    return run, labels


def rank_cnn(crop):
    ink = preprocess_image(crop)
    if not crop_has_ink(ink):
        raise ValueError("Select one clearly visible word with ink.")
    session, labels = load()
    scores = session.run(["scores"], {"ink": ink[None]})[0][0]
    if (
        scores.shape != (78,)
        or not np.isfinite(scores).all()
        or not np.isclose(scores.sum(), 1, atol=1e-4)
    ):
        raise ValueError("Unexpected CNN output.")
    return [(labels[i], float(scores[i])) for i in np.argsort(-scores)[:3]]
