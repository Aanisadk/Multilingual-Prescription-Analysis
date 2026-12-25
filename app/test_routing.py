import os

os.environ["SEHAT_SESSION_ONLY"] = "1"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import unittest
from unittest.mock import patch
from PyQt5.QtWidgets import QApplication
from PyQt5.QtTest import QTest
from engine import practice_data
from routing import shortest_path, Router, DEFAULT, graph_for
from benchmark import validate_paths, benchmark
from window import SehatGuruWindow


class PathTests(unittest.TestCase):
    def test_detour(self):
        graph = {"A": [("B", 9), ("C", 2)], "B": [("D", 1)], "C": [("B", 1), ("D", 10)]}
        self.assertEqual(shortest_path(graph, "A", "D"), (4, ("A", "C", "B", "D")))
        self.assertEqual(shortest_path(graph, "A", "A"), (0, ("A",)))

    def test_safety(self):
        for kind in ("emergency", "personal"):
            graph = graph_for(kind, True, DEFAULT)
            self.assertEqual(shortest_path(graph, "Ask", "Reply")[1][1], kind)
        for bad in (-1, float("inf"), float("nan")):
            self.assertRaises(ValueError, shortest_path, {"A": [("B", bad)]}, "A", "B")
        self.assertRaises(ValueError, shortest_path, {}, "A", "B")

    def test_reference(self):
        self.assertEqual(validate_paths()["correct"], 500)

    def test_costs_change_path(self):
        data = practice_data()["rows"]
        router = Router(DEFAULT)
        router.ask("Timing", data, [True, True], "en")
        self.assertEqual(router.ask("Timing", data, [True, True], "en")[0].method, "reuse")
        router.costs["reuse"] = 1e5
        self.assertEqual(router.ask("Timing", data, [True, True], "en")[0].method, "record")

    def test_data_boundaries(self):
        data = practice_data()["rows"]
        router = Router(DEFAULT)
        for lang, checked, condition in [
            ("en", True, ""),
            ("bn", True, ""),
            ("bn", False, ""),
            ("bn", False, "changed"),
        ]:
            call = lambda: router.ask("Timing", data, [True, checked], lang, condition)
            self.assertEqual(call()[0].method, "record")
            self.assertEqual(call()[0].method, "reuse")
        data[0]["name"] = "Edited"
        self.assertEqual(call()[0].method, "record")
        self.assertIn("Edited", call()[1])
        router.reset()
        self.assertEqual(call()[0].method, "record")

    def test_only_screened_text_reused(self):
        router = Router(DEFAULT)
        reply = dict(
            kind="education", explanation="Example", caution="Caution", ask_doctor="Question?"
        )
        q = "Explain arthritis"
        ask = lambda: router.ask(q, [], [], "en")
        with patch("engine.check"), patch(
            "engine.chat", side_effect=[reply, {"allowed": False}, reply, {"allowed": True}]
        ) as chat:
            self.assertNotIn("Example", ask()[1])
            p, t = ask()
            self.assertEqual(p.path, ("Ask", "model", "screen", "Reply"))
            self.assertIn("Example", t)
            self.assertEqual(ask()[0].method, "reuse")
            self.assertEqual(chat.call_count, 4)
            self.assertEqual(
                router.plan(q, [], [], "en", previous="Another topic").method, "model"
            )
            self.assertEqual(router.ask("I have chest pain", [], [], "en")[0].method, "emergency")

    def test_offline_benchmark(self):
        with patch("engine.chat", side_effect=AssertionError("Unexpected model call")):
            data = benchmark(1)
        self.assertEqual(data["local_questions"], 34)
        self.assertEqual(data["parity"], 34)
        self.assertEqual(data["routing"]["correct"], 40)


class DesktopRouting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_active_page(self):
        w = SehatGuruWindow()
        self.addCleanup(w.close)
        w.router.costs = DEFAULT.copy()
        w.ask("Timing")
        self.assertIn("Prescription", w.route_info.text())
        w.ask("Timing")
        self.assertIn("Saved reply", w.route_info.text())
        self.assertGreater(w.last_reply_ms, 0)
        w.clear()
        self.assertFalse(w.router.cache)
        w.ask("Timing")
        self.assertNotIn("Nova-A", w.history.toPlainText())

    def test_live_and_repeat(self):
        w = SehatGuruWindow()
        self.addCleanup(w.close)
        reply = dict(
            kind="education", explanation="Example", caution="Caution", ask_doctor="Question?"
        )
        with patch("engine.check"), patch(
            "engine.chat", side_effect=[reply, {"allowed": True}]
        ) as chat:
            w.ask("Explain arthritis")
            for _ in range(100):
                QTest.qWait(15)
                if not w.busy():
                    break
            self.assertFalse(w.busy())
            self.assertIn("Example", w.history.toPlainText())
            w.ask("Explain arthritis")
            self.assertIn("Saved reply", w.route_info.text())
            self.assertEqual(chat.call_count, 2)
