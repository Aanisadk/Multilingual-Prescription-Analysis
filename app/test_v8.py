"""Checks for the desktop clock, repeated replies and enhanced image handling."""

import os
import time
import unittest
from threading import Event
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SEHAT_SESSION_ONLY"] = "1"

from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication
from paths import METHODS, dag_path
from image_study import distance
from jobs import remaining, time_limit
from window import SehatGuruWindow
from routing import DEFAULT
from test_lab import fake
from ocr import get_image, enhance
import engine


class SpeedTests(unittest.TestCase):
    def test_short_paths(self):
        graph = {"A": [("B", 5), ("C", 1)], "C": [("B", 0)]}
        for method in METHODS.values():
            self.assertEqual(method(graph, "A", "B"), (1, ("A", "C", "B")))
            self.assertRaises(ValueError, method, {}, "A", "B")
            self.assertRaises(ValueError, method, {"A": [("B", -1)]}, "A", "B")
        self.assertRaises(ValueError, dag_path, {"A": [("A", 0)]}, "A", "B")

    def test_edit_distance(self):
        self.assertEqual(distance("Demo-A 2 mg", "Demo-A 20mg"), 1)
        self.assertEqual(distance("abc", ""), 3)

    def test_time_budget(self):
        with time_limit(time.monotonic() + 1):
            self.assertLessEqual(remaining(480), 1)
        with time_limit(time.monotonic() - 1):
            with patch("engine.HTTPConnection") as connect:
                self.assertRaises(TimeoutError, engine.call, "tags")
                connect.assert_not_called()

    def test_match_skips_one_parse(self):
        image = get_image(engine.ROOT / "demo" / "practice.png")
        example = fake()
        times = {}
        preview = enhance(image, 1536)
        with patch("engine.check"), patch("ocr.enhance") as prep, patch(
            "engine.chat", side_effect=[example["page"], example["output"], example["page"]]
        ) as chat:
            result = engine.analyze(image, prepared=preview, timings=times, fast=True)
        prep.assert_not_called()
        self.assertTrue(times["parse_reused"] and times["preview_reused"])
        self.assertEqual(chat.call_count, 3)
        self.assertEqual(result, engine.practice_data())

    def test_spelling_change_stays_pending(self):
        a, b = fake(), fake()
        b["page"]["lines"][0] = b["page"]["lines"][0].replace("Nova-A", "Nova-B")
        b["output"]["medicines"][0].update(name="Nova-B", evidence=b["page"]["lines"][0])
        with patch("engine.check"), patch(
            "engine.chat", side_effect=[a["page"], a["output"], b["page"], b["output"]]
        ) as chat:
            result = engine.analyze(get_image(engine.ROOT / "demo" / "practice.png"), fast=True)
        self.assertEqual(chat.call_count, 4)
        self.assertFalse(result["rows"][0]["name"])
        self.assertTrue(result["rows"][0]["blocked"])


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.w = SehatGuruWindow()
        self.addCleanup(self.w.close)

    def test_selector(self):
        w = self.w
        w.router.costs = DEFAULT.copy()
        for name in METHODS:
            w.path_menu.setCurrentText(name)
            self.assertFalse(w.router.cache)
            self.assertEqual(w.router.algorithm, name)
            w.ask("Timing")
            w.ask("Timing")
            self.assertIn("Saved reply", w.route_info.text())

    def test_new_picture_clears_preview(self):
        w = self.w
        w.boost.setChecked(True)
        self.assertIsNotNone(w.enhanced)
        w.load(engine.ROOT / "demo" / "fictional_hindi.png")
        self.assertIsNone(w.enhanced)

    def test_late_result_ignored(self):
        w = self.w
        release = Event()

        def slow(*args, **kw):
            release.wait(2)
            return engine.practice_data()

        with patch("window.LIMIT", 0.06), patch("window.analyze", side_effect=slow):
            w.live()
            QTest.qWait(170)
            self.assertFalse(w.busy())
            self.assertIn("PENDING", w.src)
            self.assertTrue(w.savebtn.isEnabled())
            w.load(engine.ROOT / "demo" / "fictional_hindi.png")
            release.set()
            QTest.qWait(90)
            self.assertFalse(w.rows)
            self.assertFalse(w.has_report)

    def test_late_answer_never_cached(self):
        w = self.w

        def delayed(*args):
            time.sleep(0.22)
            return "Late text"

        with patch("window.LIMIT", 0.05), patch("routing.finish_request", side_effect=delayed):
            w.ask("Explain arthritis")
            QTest.qWait(120)
            self.assertFalse(w.busy())
            self.assertIn("Pending", w.history.toPlainText())
        w.ask("Timing")
        QTest.qWait(160)
        self.assertNotIn("Late text", w.history.toPlainText())
        self.assertEqual(
            w.router.plan("Explain arthritis", w.rows, w.checks, "en").method, "model"
        )
