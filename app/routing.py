"""Choose the cheapest eligible reply path. No graph edge can authorize a medical action."""

from dataclasses import dataclass
from paths import METHODS, dijkstra as shortest_path
from engine import FIELDS
import json
from pathlib import Path
from time import perf_counter_ns
from collections import OrderedDict

from health import COPY, route, finish_request
from references import note_for
from ocr import detect_language

PROFILE = Path(__file__).resolve().parent.parent / "routing_costs.json"
# Starter estimates in microseconds, not measured performance claims.
DEFAULT = dict(reuse=3.0, record=100.0, note=20.0, model=500000.0, screen=200000.0)


def record_key(rows, checks, lang, condition):
    # Only a matching question and an unchanged record may use a saved answer.
    fields = (*FIELDS, "edited", "unclear", "blocked", "page_conflict")
    values = tuple(tuple(row.get(k) for k in fields) for row in rows)
    return lang, condition, tuple(checks), values


def read_costs():
    costs = DEFAULT.copy()
    try:
        profile = json.loads(PROFILE.read_text(encoding="utf-8"))
        for k in ("reuse", "record", "note"):
            value = profile[k]
            if type(value) in (float, int) and 0 < value < 1_000_000:
                costs[k] = value
    except (OSError, KeyError, ValueError, TypeError):
        return DEFAULT.copy()
    return costs


def graph_for(kind, hit, cost):
    # Safety rules and available information determine which edges exist.
    # Only alternatives for the same kind of answer can compete.
    if kind in ("emergency", "personal"):
        return {"Ask": [(kind, 0)], kind: [("Reply", 0)]}
    graph = {"Ask": [(kind, cost[kind])]}
    if kind == "model":
        graph["model"] = [("screen", cost["screen"])]
        graph["screen"] = [("Reply", 0)]
    else:
        graph[kind] = [("Reply", 0)]
    if hit:
        graph["Ask"].append(("reuse", cost["reuse"]))
        graph["reuse"] = [("Reply", 0)]
    return graph


@dataclass
class Plan:
    question: str
    language: str
    condition: str
    previous: str
    category: str
    key: tuple
    path: tuple
    cost: float
    started: int
    planned: int
    card: str = ""
    saved: str = ""

    @property
    def method(self):
        return self.path[1]

    @property
    def planning_us(self):
        return (self.planned - self.started) / 1000

    @property
    def label(self):
        return {
            "reuse": "Saved reply",
            "record": "Prescription",
            "note": "Reference",
            "model": "Health check",
            "personal": "Safety",
            "emergency": "Urgent",
        }[self.method]


class Router:
    def __init__(self, costs=None, algorithm="Dijkstra"):
        self.algorithm = algorithm
        self.costs = read_costs() if costs is None else costs.copy()
        self.cache = OrderedDict()
        self.version = None

    def reset(self):
        self.cache.clear()
        self.version = None

    def plan(self, question, rows, checks, language, condition="", previous=""):
        started = perf_counter_ns()
        lang = detect_language(question) if language == "auto" else language
        category = route(question)
        state = record_key(rows, checks, lang, condition)
        if self.version != state:
            self.cache.clear()
            self.version = state
        card = ""
        if category not in ("emergency", "personal"):
            card = note_for(question, lang)
        kind = "note" if card else ("model" if category == "health" else category)
        context = previous if kind == "model" and previous != question else ""
        key = (question, lang, kind, context)
        saved = self.cache.get(key, "")
        graph = graph_for(kind, bool(saved), self.costs)
        cost, path = METHODS[self.algorithm](graph, "Ask", "Reply")
        return Plan(
            question,
            lang,
            condition,
            context,
            category,
            key,
            path,
            cost,
            started,
            perf_counter_ns(),
            card,
            saved,
        )

    def execute(self, plan, rows, checks):
        lang = plan.language
        if plan.method == "reuse":
            self.cache.move_to_end(plan.key)
            return plan.saved
        if plan.method == "emergency":
            return COPY[lang][2]
        if plan.method == "personal":
            return COPY[lang][1]
        if plan.method == "note":
            reply = COPY[lang][0] + "\n" + plan.card
        else:
            reply = finish_request(
                plan.question, rows, checks, lang, plan.condition, plan.previous, plan.category
            )
        # Only a screened education answer can be reused on the model branch.
        # Refusals, unavailable models and pending names are retried next time.
        if plan.method != "model" or reply.startswith(COPY[lang][0] + "\n• "):
            self.cache[plan.key] = reply
            if len(self.cache) > 24:
                self.cache.popitem(last=False)
        return reply

    def ask(self, question, rows, checks, language, condition="", previous=""):
        plan = self.plan(question, rows, checks, language, condition, previous)
        return plan, self.execute(plan, rows, checks)
