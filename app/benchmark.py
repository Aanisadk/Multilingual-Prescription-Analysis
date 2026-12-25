"""Offline timing and path checks, with a separate optional Ollama run."""

import csv
import json
import math
import platform
import random
import sys
from datetime import datetime
from pathlib import Path
from statistics import median
from time import perf_counter_ns, monotonic
from jobs import time_limit, LIMIT
from engine import ROOT, practice_data
from routing import DEFAULT, PROFILE, Router, shortest_path
from health import respond, COPY

questions = list(csv.DictReader((ROOT / "routing_cases.csv").open(encoding="utf-8")))
rows = practice_data()["rows"]
checks = [True, True]
clock = perf_counter_ns


def summary(values):
    times = sorted(values)
    return dict(
        n=len(times),
        median_us=round(median(times), 3),
        p95_us=round(times[math.ceil(len(times) * 0.95) - 1], 3),
    )


def exhaustive(g, node, target, visited=()):
    # Independent reference for tiny graphs only.
    if node == target:
        return 0
    scores = [
        cost + exhaustive(g, nxt, target, visited + (node,))
        for nxt, cost in g[node]
        if nxt not in visited + (node,)
    ]
    return min(scores, default=math.inf)


def validate_paths():
    rng = random.Random(207)
    correct = 0
    unreachable = 0
    for _ in range(500):
        n = rng.randint(3, 7)
        g = {
            i: [(j, rng.randint(0, 40)) for j in range(n) if i != j and rng.random() < 0.38]
            for i in range(n)
        }
        expected = exhaustive(g, 0, n - 1)
        try:
            cost, path = shortest_path(g, 0, n - 1)
            actual = sum(dict(g[a])[b] for a, b in zip(path, path[1:]))
            correct += int(path[0] == 0 and path[-1] == n - 1 and cost == actual == expected)
        except ValueError:
            unreachable += int(math.isinf(expected))
            correct += int(math.isinf(expected))
    return dict(total=500, correct=correct, unreachable=unreachable)


def calibrate():
    # Estimate local branch work only. Do not time answers on the labelled question set here.
    router = Router(DEFAULT)
    samples = {"record": [], "note": [], "reuse": []}
    for q in ["Duration for #1?", "Strength for #2?", "fever", "ayurveda safety"]:
        router.reset()
        first = router.plan(q, rows, checks, "en")
        router.execute(first, rows, checks)
        repeat = router.plan(q, rows, checks, "en")
        for plan in (first, repeat):
            for _ in range(100):
                begin = clock()
                router.execute(plan, rows, checks)
                samples[plan.method].append((clock() - begin) / 1000)
    return {k: max(0.001, summary(v)["median_us"]) for k, v in samples.items()}


def benchmark(rounds=60, save_profile=False):
    costs = calibrate()
    if save_profile:
        PROFILE.write_text(json.dumps(costs, indent=2), encoding="utf-8")
    r = Router({**DEFAULT, **costs})
    cases = []
    local = []
    for row in questions:
        q, lang = row["question"], row["language"]
        r.reset()
        p = r.plan(q, rows, checks, lang)
        cases.append({**row, "actual": p.method})
        if p.method != "model" and row["category"] != "model":
            local.append((q, lang))
    times = {key: [] for key in ("direct", "first", "repeat", "planning")}
    same = hits = 0
    rng = random.Random(303)
    for round_number in range(rounds + 2):
        rng.shuffle(local)
        for q, lang in local:
            r.reset()
            # Alternate ordering so neither always runs first.
            for op in (["direct", "routed"] if round_number % 2 else ["routed", "direct"]):
                if op == "direct":
                    t = clock()
                    reference = respond(q, rows, checks, lang)
                    direct = (clock() - t) / 1000
                else:
                    t = clock()
                    plan, one = r.ask(q, rows, checks, lang)
                    first = (clock() - t) / 1000
                    t = clock()
                    next_plan, two = r.ask(q, rows, checks, lang)
                    repeat = (clock() - t) / 1000
            if round_number >= 2:
                hits += next_plan.method == "reuse"
                same += int(reference == one == two)
                times["direct"].append(direct)
                times["first"].append(first)
                times["repeat"].append(repeat)
                times["planning"].append(plan.planning_us)
    return dict(
        python=platform.python_version(),
        os=platform.system(),
        rounds=rounds,
        local_questions=len(local),
        costs_us=costs,
        graph=validate_paths(),
        routing=dict(correct=sum(x["category"] == x["actual"] for x in cases), total=len(cases)),
        cases=cases,
        parity=same,
        hits=hits,
        summary={k: summary(v) for k, v in times.items()},
    )


def live():
    import engine

    engine.check()
    r = Router()
    samples = []
    # Fixed educational questions only. Never load a user image or history.
    for q in (
        "What are common symptoms of asthma?",
        "Explain arthritis",
        "How does the immune system work?",
    ):
        r.reset()
        for run in ("first", "repeat"):
            print("Local Qwen", q, run, flush=True)
            start = clock()
            try:
                with time_limit(monotonic() + LIMIT):
                    p, text = r.ask(q, [], [], "en")
            except TimeoutError:
                r.reset()
                samples.append(
                    dict(
                        question=q,
                        run=run,
                        path="model",
                        ms=round((clock() - start) / 1e6, 2),
                        result="pending",
                    )
                )
                print(run, "Pending. Time limit reached.")
                continue
            elapsed = (clock() - start) / 1e6
            status = (
                "education"
                if text.startswith(COPY["en"][0] + "\n• ")
                else "withheld or unavailable"
            )
            samples.append(
                dict(question=q, run=run, path=p.method, ms=round(elapsed, 2), result=status)
            )
            print(p.method, status, round(elapsed, 2), "ms")
    return samples


def desktop(rounds=10):
    """Exercise the actual Qt Ask handler on fictional records in an isolated process."""
    import os

    os.environ["SEHAT_SESSION_ONLY"] = "1"
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from main import create
    from languages import CODES

    app, w = create()
    w.tabs.setCurrentIndex(2)
    w.router.costs.update(calibrate())
    results = {"first": [], "repeat": []}
    try:
        for n in range(rounds + 1):
            for row in questions:
                if (
                    row["category"] == "model"
                    or w.router.plan(row["question"], w.rows, w.checks, row["language"]).method
                    == "model"
                ):
                    continue
                w.output.setCurrentIndex(CODES.index(row["language"]))
                w.lang.setCurrentIndex(CODES.index(row["language"]) + 1)
                w.clear_topic()
                w.history.clear()
                app.processEvents()
                for run in results:
                    w.ask(row["question"])
                    if w.busy():
                        raise RuntimeError("Unexpected model call during local benchmark.")
                    if n:
                        results[run].append(round(w.last_reply_ms * 1000, 3))
                    app.processEvents()
        return {k: summary(v) for k, v in results.items()}
    finally:
        w.close()


if __name__ == "__main__":
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    folder = ROOT.parent / ("Ask_speed_" + stamp)
    folder.mkdir()
    if "--live" in sys.argv:
        data = live()
    else:
        data = benchmark(save_profile=True)
        print("Shortest paths", data["graph"])
        print("Question routing", data["routing"])
        for key, stats in data["summary"].items():
            print(key, stats)
        print("Core timings in microseconds. No live model or image analysis.")
        if "--desktop" in sys.argv:
            data["desktop"] = desktop()
            print("Desktop Ask, in microseconds", data["desktop"])
        print("Close and reopen the app to use the new local estimates.")
    (folder / "results.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("Saved", folder)
