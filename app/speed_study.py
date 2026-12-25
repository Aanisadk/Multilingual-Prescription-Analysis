"""Time the same route choices with different algorithms, then time actual local replies."""

import csv
import json
import math
import random
from datetime import datetime
from time import perf_counter_ns, monotonic
from jobs import time_limit, LIMIT
from benchmark import questions, exhaustive, summary, benchmark, desktop
from paths import METHODS
from routing import DEFAULT, graph_for
from engine import ROOT, analyze
from ocr import get_image


def test_graphs():
    # Acyclic cases let every algorithm solve exactly the same tasks.
    rng = random.Random(808)
    for _ in range(500):
        n = rng.randint(3, 8)
        graph = {
            i: [(j, rng.randint(0, 20)) for j in range(i + 1, n) if rng.random() < 0.45]
            for i in range(n)
        }
        yield graph, n - 1


def correct(solve, g, last, expected):
    try:
        cost, route = solve(g, 0, last)
    except ValueError as exc:
        return math.isinf(expected) and str(exc) == "No eligible path."
    actual = sum(dict(g[u])[v] for u, v in zip(route, route[1:]))
    return route[0] == 0 and route[-1] == last and expected == cost == actual


def compare_paths(folder):
    scores = {k: 0 for k in METHODS}
    unreachable = 0
    for graph, last in test_graphs():
        expected = exhaustive(graph, 0, last)
        unreachable += int(math.isinf(expected))
        for name, solve in METHODS.items():
            scores[name] += int(correct(solve, graph, last, expected))

    # One empty-cache and one eligible-repeat graph per labelled question.
    graphs = []
    for row in questions:
        for hit in (False, True):
            graphs.append(graph_for(row["category"], hit, DEFAULT))
    rng = random.Random(801)
    names = list(METHODS)
    raw = []
    for run in range(105):
        rng.shuffle(graphs)
        rng.shuffle(names)
        for name in names:
            solve = METHODS[name]
            t = perf_counter_ns()
            for g in graphs:
                solve(g, "Ask", "Reply")
            us = (perf_counter_ns() - t) / 1000 / len(graphs)
            if run >= 5:
                raw.append(dict(batch=run - 4, method=name, us_per_graph=us))
    with (folder / "path_batches.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=raw[0].keys())
        writer.writeheader()
        writer.writerows(raw)
    return dict(
        graphs=500,
        unreachable=unreachable,
        per_batch=len(graphs),
        algorithms={
            name: dict(
                matches=scores[name],
                **summary([r["us_per_graph"] for r in raw if r["method"] == name])
            )
            for name in METHODS
        },
    )


def live_image(folder):
    # Works with a local Ollama installation. No private pages are used.
    result = []
    for name in ["practice.png", "fictional_printed.png"]:
        times = {}
        image = get_image(ROOT / "demo" / name)
        start = monotonic()
        try:
            with time_limit(start + LIMIT):
                data = analyze(image, print, timings=times, fast=True)
            if monotonic() - start >= LIMIT:
                raise TimeoutError
        except TimeoutError:
            data = {"kind": "pending", "rows": []}
            times["total_ms"] = (monotonic() - start) * 1000
        result.append(
            dict(file=name, kind=data["kind"], row_count=len(data["rows"]), timings=times)
        )
        (folder / "live_image.json").write_text(json.dumps(result, indent=2))
        print(name, data["kind"], times, flush=True)
    print("Enhancement and original reading may overlap. Use total_ms for wall time.")


def offline(folder):
    report = compare_paths(folder)
    (folder / "paths.json").write_text(json.dumps(report, indent=2))
    for name, measure in report["algorithms"].items():
        print(name, measure["matches"], "/ 500,", measure["median_us"], "us per graph")
    local = benchmark()
    local["desktop"] = desktop()
    (folder / "ask.json").write_text(
        json.dumps(local, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("Ask insertion time in microseconds", local["desktop"])


if __name__ == "__main__":
    import sys

    folder = ROOT.parent / ("Study_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    folder.mkdir()
    if "--live-image" in sys.argv:
        live_image(folder)
    else:
        offline(folder)
    print("Saved", folder)
