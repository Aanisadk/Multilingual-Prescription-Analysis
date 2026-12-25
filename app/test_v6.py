"""V6 checks use temporary records and simulated local inference."""

from html import unescape
import os

os.environ["SEHAT_SESSION_ONLY"] = "1"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock
from PyQt5.QtWidgets import QApplication
from PyQt5.QtTest import QTest
from engine import ROOT, practice_data
from languages import CODES, PENDING, REPORT, pending_text
from readback import TEXT
from health import respond, route, COPY
from records import Archive, HistoryDialog
from window import SehatGuruWindow
from export_report import report_html, export_pdf
from test_lab import simulate


class HealthTests(unittest.TestCase):
    def test_urgent_and_personal(self):
        with patch("engine.chat") as chat:
            for q in [
                "I have chest pain",
                "আমি শ্বাস নিতে পারছি না",
                "மூச்சுத் திணறல்",
                "বুকে ব্যথা",
            ]:
                self.assertIn("112", respond(q, [], [], "auto"))
            for q in (
                "কী ওষুধ খাব?",
                "Which medicine can I take for a fever?",
                "What do I have?",
                "Should I double my dose?",
            ):
                self.assertEqual(route(q), "personal", q)
            chat.assert_not_called()

    def test_examples(self):
        for lang in CODES:
            for q in ("What is fever?", "What is Azithromycin used for?", "Is Ayurveda safe?"):
                self.assertIn("https://", respond(q, [], [], lang))

    def test_context_is_limited(self):
        rows = practice_data()["rows"]
        reply = dict(
            kind="education",
            explanation="Explanation.",
            caution="Caution.",
            ask_doctor="What are the risks?",
        )
        with patch("engine.check"), patch(
            "engine.chat", side_effect=[reply, {"allowed": True}]
        ) as chat:
            self.assertIn(
                "Explanation.",
                respond(
                    "What are the side effects of #1?", rows, [True, False], "en", "Condition A"
                ),
            )
            prompt = chat.call_args_list[0].args[0]
            self.assertIn("Nova-A", prompt)
            self.assertIn("Condition A", prompt)
            self.assertNotIn("10 mg", prompt)
            self.assertNotIn("Luma-B", prompt)
            self.assertIn(
                "Pending", respond("What are the side effects of #2?", rows, [True, False], "en")
            )
            self.assertEqual(chat.call_count, 2)

    def test_screen_rejection_and_offline(self):
        result = dict(
            kind="education",
            explanation="Use this remedy.",
            caution="Caution",
            ask_doctor="Risks?",
        )
        with patch("engine.check"), patch(
            "engine.chat", side_effect=[result, {"allowed": False}]
        ):
            self.assertEqual(respond("Explain arthritis", [], [], "en"), COPY["en"][1])
        with patch("engine.check"), patch(
            "engine.chat", return_value=dict(result, explanation="Take 5 mg")
        ):
            self.assertEqual(respond("Explain arthritis", [], [], "en"), COPY["en"][3])
        with patch("engine.check", side_effect=RuntimeError("offline")):
            self.assertEqual(respond("Explain arthritis", [], [], "en"), COPY["en"][3])

    def test_record_questions(self):
        rows = practice_data()["rows"]
        self.assertIn("evening", respond("What is the timing for #2?", rows, [False] * 2, "en"))
        self.assertNotIn("Luma-B", respond("১ নম্বরের ডোজ কী?", rows, [False] * 2, "bn"))


class RecentTests(unittest.TestCase):
    def test_session_limit_and_removal(self):
        a = Archive()
        for i in range(28):
            key = a.put(None, [], [], False, "ASK", str(i))
        self.assertEqual(len(a.entries), 25)
        self.assertEqual(a.entries[0]["chat"], "27")
        a.remove(key)
        a.put(key, [], [], False, "ASK", "deleted")
        self.assertEqual(len(a.entries), 24)
        a.remove()
        self.assertFalse(a.entries)

    def test_disk_adapter(self):
        # Mock the operating system API. This tests storage logic only.
        provider = Mock()
        provider.CryptProtectData.return_value = b"protected"
        with TemporaryDirectory() as d:
            a = Archive(Path(d), provider)
            a.put(None, practice_data()["rows"], [True, False], False, "TEST", "hello")
            self.assertEqual(a.path.read_bytes(), b"protected")
            data = provider.CryptProtectData.call_args.args[0]
            self.assertNotIn(b"evidence", data)
            provider.CryptUnprotectData.return_value = ("Sehat Guru", data)
            b = Archive(Path(d), provider)
            self.assertEqual(b.entries, a.entries)
            provider.CryptUnprotectData.side_effect = ValueError("unavailable")
            c = Archive(Path(d), provider)
            self.assertIsNone(c.path)
            self.assertEqual(a.path.read_bytes(), b"protected")

    def test_disabled(self):
        a = Archive()
        a.enabled = False
        a.put(None, [], [], False, "ASK", "do not keep")
        self.assertFalse(a.entries)


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.w = SehatGuruWindow()
        self.addCleanup(self.w.close)

    def test_partial_and_history_pdf(self):
        w = self.w
        data = practice_data()
        data["rows"][0].update(dose="", unclear=True, blocked=True, page_conflict=True)
        data["comparison"] = ["untrusted"]
        w.results(data, "QWEN TEST")
        self.assertTrue(w.savebtn.isEnabled())
        self.assertFalse(w.complete.isChecked())
        self.assertEqual(w.edits[2].placeholderText(), "Pending")
        w.ask("Timing")
        h = HistoryDialog(w, w.archive, "en")
        self.assertIn("Nova-A", h.details.toPlainText())
        self.assertIn("Timing", h.details.toPlainText())
        with TemporaryDirectory() as d:
            path = Path(d) / "record.pdf"
            with patch("records.QFileDialog.getSaveFileName", return_value=(str(path), "")):
                h.export()
            self.assertTrue(path.read_bytes().startswith(b"%PDF"))
            for i, code in enumerate(CODES):
                w.output.setCurrentIndex(i)
                self.assertIn(PENDING[code], w.summary.toPlainText())
                html = report_html(w.rows, w.checks, w.src, code)
                self.assertIn(pending_text(code), unescape(html))
                self.assertIn(REPORT[code][0], html)
                self.assertIn("Nova-A", html)
                self.assertNotIn("untrusted", html)
                self.assertNotIn(TEXT[code][3], html)
                export_pdf(path, w.rows, w.checks, w.src, code)
                self.assertGreater(path.stat().st_size, 500)
        h.close()

    def test_zero_rows(self):
        w = self.w
        w.clear()
        self.assertFalse(w.savebtn.isEnabled())
        w.live_done({"kind": "unreadable", "rows": [], "lines": []})
        self.assertTrue(w.savebtn.isEnabled())
        self.assertIn("Pending", w.summary.toPlainText())
        with TemporaryDirectory() as d:
            path = Path(d) / "empty.pdf"
            with patch("window.QFileDialog.getSaveFileName", return_value=(str(path), "")):
                w.savebtn.click()
            self.assertTrue(path.read_bytes().startswith(b"%PDF"))

    def test_new_search(self):
        w = self.w
        w.condition.setText("Earlier condition")
        w.ask("Timing")
        self.assertTrue(w.archive.entries)
        with patch(
            "window.QFileDialog.getOpenFileName",
            return_value=(str(ROOT / "demo" / "practice.png"), ""),
        ), patch("engine.call", side_effect=simulate):
            w.newbtn.click()
            for _ in range(300):
                if not w.busy():
                    break
                QTest.qWait(20)
        self.assertFalse(w.busy())
        self.assertTrue(w.src.startswith("QWEN"))
        self.assertEqual(w.condition.text(), "")
        self.assertFalse(w.history.toPlainText())
        self.assertEqual(len(w.archive.entries), 2)
        self.assertFalse(w.archive.entries[0]["chat"])
        w.verify.click()
        self.assertTrue(w.archive.entries[0]["checks"][0])
        self.assertEqual(len(w.archive.entries), 2)
        with patch("window.QFileDialog.getOpenFileName", return_value=("", "")):
            w.newbtn.click()
        self.assertIsNone(w.image)
        self.assertFalse(w.rows)
        self.assertFalse(w.savebtn.isEnabled())
        self.assertEqual(len(w.archive.entries), 2)
