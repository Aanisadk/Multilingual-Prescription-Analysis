"""Fixed-protocol handwritten word experiment. Pin the data and keep test out of fitting."""

from pathlib import Path
from collections import Counter
import argparse, json, time, sys
import numpy as np
from sklearn.metrics import f1_score, confusion_matrix
from train import fetch_data
from baseline import extract_hog
from sklearn.svm import SVC


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--cache", type=Path, default=Path(".benchmark_cache"))
    cli.add_argument("--output", type=Path, default=Path("experiment"))
    opts = cli.parse_args()
    dest = opts.output
    dest.mkdir(exist_ok=True, parents=True)
    data, labels, counts, sources = fetch_data(opts.cache)
    expected = json.loads(
        (Path(__file__).parent / "results_baseline/baseline_metrics.json").read_text()
    )
    if counts != expected["split_counts"] or {k: v["sha256"] for k, v in sources.items()} != {
        k: v["sha256"] for k, v in expected["benchmark_source_files"].items()
    }:
        raise ValueError(
            "Dataset version or cleaning differs from the reference. Investigate before comparison."
        )
    print("Verified source digests and cleaned splits.", counts, flush=True)
    x = {}
    y = {}
    for split, (images, names) in data.items():
        x[split] = np.stack([extract_hog(im) for im in images]).astype(np.float32)
        y[split] = np.asarray(names)
    print("Feature dimension:", x["train"].shape[1], flush=True)
    # All fixed baselines use precisely the same preprocessed word crops.
    classes = np.unique(y["train"])
    centers = np.stack([x["train"][y["train"] == label].mean(axis=0) for label in classes])

    def nearest(q, prototypes, names):
        sq_distance = (prototypes**2).sum(1)[None, :] - 2 * q @ prototypes.T
        return names[sq_distance.argmin(1)]

    svm = SVC(kernel="rbf", C=2.0, gamma=0.5, cache_size=650)
    start = time.monotonic()
    svm.fit(x["train"], y["train"])
    print("SVM training seconds:", round(time.monotonic() - start, 2), flush=True)
    assert np.array_equal(svm.classes_, classes)
    np.savez_compressed(
        dest / "medname_hog_svm.npz",
        support_vectors=svm.support_vectors_.astype(np.float32),
        n_support=svm.n_support_.astype(np.int32),
        dual_coef=svm.dual_coef_.astype(np.float32),
        intercept=svm.intercept_.astype(np.float32),
        gamma=np.array(0.5),
        labels=classes,
        classes=classes,
    )
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
    from hog_runtime import load_model, ovo_votes

    model = load_model(str(dest / "medname_hog_svm.npz"))
    acc = {}
    for s in ["validation", "test"]:
        pred = {
            "Nearest centroid": nearest(x[s], centers, classes),
            "1-nearest neighbor": nearest(x[s], x["train"], y["train"]),
            "RBF SVM": svm.predict(x[s]),
        }
        acc[s] = {}
        for name, p in pred.items():
            acc[s][name] = dict(
                correct=int((p == y[s]).sum()),
                total=len(p),
                accuracy=float(np.mean(p == y[s])),
                macro_f1=float(
                    f1_score(y[s], p, average="macro", labels=classes, zero_division=0)
                ),
            )
        print(s, acc[s], flush=True)
        if s == "test":
            portable = np.asarray(
                [classes[ovo_votes(feat, *model[:-1]).argmax()] for feat in x[s]]
            )
            acc["export_mismatches"] = int((portable != pred["RBF SVM"]).sum())
            acc["export_test_correct"] = int((portable == y[s]).sum())
            print("Export mismatches:", acc["export_mismatches"], flush=True)
            cm = confusion_matrix(y[s], portable, labels=classes)
            import csv

            with (dest / "confusion_matrix.csv").open("w", newline="", encoding="utf8") as f:
                writer = csv.writer(f)
                writer.writerow(["reference / prediction"] + list(classes))
                for label, counts_row in zip(classes, cm):
                    writer.writerow([label] + list(counts_row))
    acc.update(
        scope="Single cropped Latin-script medicine words only. No page, patient or clinical accuracy.",
        classes=len(classes),
        split_counts=counts,
        sources=sources,
    )
    (dest / "metrics.json").write_text(json.dumps(acc, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
