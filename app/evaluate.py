"""Run on manually labelled de-identified images. No user corrections in model metrics."""

import argparse, json, time
from collections import Counter
from pathlib import Path
from engine import FIELDS, KINDS, MODEL, ROOT, clean, analyze, check
from ocr import get_image


def compare(truth, pred):
    # Count duplicate rows separately and preserve the pairing between medicines and fields.
    def pairs(rows, field):
        if field == "whole_row":
            return Counter(tuple(clean(r[k]) for k in FIELDS) for r in rows)
        return Counter((clean(r["name"]), clean(r[field])) for r in rows if clean(r[field]))

    out = {}
    for field in (*FIELDS, "whole_row"):
        expected, found = pairs(truth, field), pairs(pred, field)
        out[field] = Counter(
            tp=sum((expected & found).values()),
            fp=sum((found - expected).values()),
            fn=sum((expected - found).values()),
        )
    return out


def scores(c):
    a, b, d = c["tp"], c["fp"], c["fn"]

    def ratio(x, y):
        return round(x / y, 5) if y else None

    return {
        **c,
        "precision": ratio(a, a + b),
        "recall": ratio(a, a + d),
        "f1": ratio(2 * a, 2 * a + b + d),
    }


def run(manifest, destination):
    entries = json.loads(manifest.read_text(encoding="utf8"))
    if not isinstance(entries, list) or not entries:
        raise ValueError("Expected a nonempty list.")
    if destination.exists():
        raise FileExistsError("Choose an unused results filename. Previous runs are preserved.")
    paths = set()
    for ref in entries:
        path = (manifest.parent / ref["image"]).resolve()
        if path in paths or not path.is_file():
            raise ValueError("Duplicate or missing image in manifest.")
        paths.add(path)
        if ref["kind"] not in KINDS or bool(ref["rows"]) != (ref["kind"] == "prescription"):
            raise ValueError("Check the expected page type and rows.")
        for r in ref["rows"]:
            if (
                set(r) != set(FIELDS)
                or not all(isinstance(v, str) and len(v) <= 140 for v in r.values())
                or not r["name"].strip()
            ):
                raise ValueError(
                    "Each reference must contain six text fields. Use empty strings for absent values."
                )
    check()
    counts = {
        view: {k: Counter(tp=0, fp=0, fn=0) for k in (*FIELDS, "whole_row")}
        for view in ("original", "enhanced", "combined")
    }
    pages = []
    for i, ref in enumerate(entries, 1):
        print("Running", i, "of", len(entries), flush=True)
        im = get_image(manifest.parent / ref["image"])
        start = time.monotonic()
        try:
            views = {}
            output = analyze(im, audit=views)
        except ValueError:
            output = {"kind": "unparsed", "rows": []}
        elapsed = round(time.monotonic() - start, 2)
        views["combined"] = output["rows"]
        for view, totals in counts.items():
            predictions = [r for r in views.get(view, []) if r.get("name")]
            for k, c in compare(ref["rows"], predictions).items():
                totals[k].update(c)
        pages.append(
            dict(
                index=i,
                expected=ref["kind"],
                predicted=output["kind"],
                seconds=elapsed,
                extracted_rows=sum(bool(r["name"]) for r in output["rows"]),
                withheld_rows=sum(bool(r.get("blocked")) for r in output["rows"]),
                disagreement="comparison" in output,
                enhanced_run="enhanced" in views,
                unclear_rows=sum(bool(r["flags"] or r["unclear"]) for r in output["rows"]),
            )
        )
    result = dict(
        model=MODEL,
        scope="Unedited full-page extraction, scored on this manifest only",
        pages=pages,
        document_accuracy=sum(p["expected"] == p["predicted"] for p in pages) / len(pages),
        metrics={k: scores(c) for k, c in counts["combined"].items()},
        by_view={
            view: {k: scores(c) for k, c in totals.items()} for view, totals in counts.items()
        },
        comparison="Case-sensitive after whitespace and NFC normalization. Skipped reads count as empty.",
    )
    with destination.open("x", encoding="utf8") as file:
        json.dump(result, file, indent=2)
    print("Saved", destination)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("manifest", type=Path, nargs="?", default=ROOT / "demo" / "labels.json")
    p.add_argument(
        "--out",
        type=Path,
        default=Path("page_results_" + time.strftime("%Y%m%d_%H%M%S") + ".json"),
    )
    args = p.parse_args()
    try:
        run(args.manifest, args.out)
    except (RuntimeError, ValueError, OSError, KeyError) as err:
        raise SystemExit(str(err))
