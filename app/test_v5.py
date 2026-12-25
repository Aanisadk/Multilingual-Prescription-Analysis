"""Regression checks for the two-view reader and language choices."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SEHAT_SESSION_ONLY"] = "1"
from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QFontDatabase
from PyQt5.QtTest import QTest
from PyQt5.QtCore import Qt
from PIL import Image, ImageDraw
import engine
import ocr
import evaluate
from readback import LABELS, TEXT, answer
from languages import CODES, PACKS, ACTIONS
from export_report import export_pdf
from window import SehatGuruWindow


def page_with(name="Azitomysin", strength="10 mg"):
    # Synthetic spelling example only.
    text = (engine.ROOT / "demo" / "practice.json").read_text()
    return json.loads(text.replace("Nova-A", name).replace("10 mg", strength))


def run_two(first, second):
    image = ocr.get_image(engine.ROOT / "demo" / "practice.png")
    responses = [first["page"], first["output"], second["page"], second["output"]]
    with patch("engine.check"), patch("engine.chat", side_effect=responses) as send:
        result = engine.analyze(image)
        assert send.call_count == 4
        assert send.call_args_list[0].args[0] == send.call_args_list[2].args[0]
    return result


class Reading(unittest.TestCase):
    def test_source_spelling(self):
        data = run_two(page_with(), page_with())
        self.assertEqual(data["rows"][0]["name"], "Azitomysin")
        self.assertTrue(engine.ready(data["rows"], [True, True]))

    def test_substitution_is_withheld(self):
        for alt in ("Ceftriaxone", "Azithromycin", "azitomysin"):
            data = run_two(page_with(), page_with(alt))
            rows = data["rows"]
            self.assertTrue(all(not rows[0][k] for k in engine.FIELDS))
            self.assertEqual(rows[1]["name"], "Luma-B")
            self.assertIn(alt, data["comparison"][0])
            self.assertNotIn(alt, answer("All fields", rows, [True] * 2, "bn"))
            self.assertFalse(engine.ready(rows, [True, True]))

    def test_wrong_digits(self):
        rows = run_two(page_with(), page_with(strength="1.0 mg"))["rows"]
        self.assertEqual(rows[0]["name"], "Azitomysin")
        self.assertFalse(rows[0]["strength"])
        rows[0]["strength"] = "10 mg"
        self.assertFalse(engine.ready(rows, [True] * 2))
        for txt in ("0.5 mg", ".5 mg", "25 mg", "5 mg/ml", "1/5 mg", "5 mgx"):
            self.assertFalse(engine.supported("5 mg", txt), txt)
        self.assertFalse(engine.supported("Nova", "Nova-A"))
        self.assertFalse(engine.supported("ওষুধ", "ওষুধের"))

    def test_one_view_only(self):
        doc = page_with()
        with patch("engine.check"), patch(
            "engine.chat",
            side_effect=[{"kind": "unreadable", "lines": []}, doc["page"], doc["output"]],
        ):
            data = engine.analyze(ocr.get_image(engine.ROOT / "demo" / "practice.png"))
        self.assertTrue(data["comparison"])
        self.assertTrue(all(r["blocked"] and not r["name"] for r in data["rows"]))

    def test_extra_row_or_ambiguity(self):
        shorter = page_with()
        shorter["output"]["medicines"].pop()
        self.assertFalse(any(r["name"] for r in run_two(page_with(), shorter)["rows"]))
        doc = page_with()
        doc["output"]["medicines"][0]["unclear"] = True
        self.assertFalse(run_two(doc, doc)["rows"][0]["name"])
        doc = page_with()
        doc["output"]["medicines"][0]["name"] = "Azithromycin"
        self.assertFalse(run_two(doc, doc)["rows"][0]["name"])

    def test_enhancement_preserves_source(self):
        img = Image.new("RGB", (300, 150), "#aca8ac")
        ImageDraw.Draw(img).line((3, 24, 280, 75), fill="#999799", width=3)
        original = img.tobytes()
        enhanced = ocr.enhance(img, 600)
        self.assertEqual(enhanced.size, (600, 300))
        self.assertEqual(img.tobytes(), original)
        lo, hi = enhanced.getextrema()
        self.assertGreater(hi - lo, 25)

    def test_crop_disagreement(self):
        image = Image.new("RGB", (110, 65), "white")
        with patch("engine.check"), patch(
            "engine.chat", side_effect=[{"lines": ["A", "B"]}, {"lines": ["A", "C"]}]
        ):
            output = ocr.handwriting(image)
        self.assertTrue(output.startswith("A\n[?]"))

    def test_view_metrics(self):
        from test_lab import simulate

        with tempfile.TemporaryDirectory() as d, patch("engine.call", side_effect=simulate):
            path = Path(d) / "summary.json"
            evaluate.run(engine.ROOT / "demo" / "labels.json", path)
            self.assertNotIn("Nova-A", path.read_text())
            results = json.loads(path.read_text())
            for name in ("original", "enhanced", "combined"):
                self.assertEqual(results["by_view"][name]["name"]["tp"], 2)

    def test_manual_and_auto(self):
        questions = [
            "Medicine names",
            "ওষুধের নাম",
            "दवा का नाम",
            "மருந்தின் பெயர்",
            "మందు పేరు",
            "औषधाचे नाव",
            "દવાનું નામ",
            "دوا کا نام",
            "औषधिको नाम",
            "ঔষধৰ নাম",
        ]
        data = engine.practice_data()["rows"]
        for lang, q in zip(CODES, questions, strict=True):
            self.assertEqual(ocr.detect_language(q), lang, q)
            result = answer(q + " #2", data, [False, False], "auto")
            self.assertIn("Luma-B", result, q)
            self.assertNotIn("Nova-A", result)
            self.assertIn(LABELS[lang][0], result)
            self.assertNotIn("Nova-A", answer("UnknownDrug dose?", data, [False] * 2, lang))
            self.assertNotIn("Nova-A", answer("Is this safe?", data, [False] * 2, lang))
            self.assertTrue(answer(q, [], [], lang))
            self.assertIn("morning", answer("Timing", data, [False] * 2, lang))
            self.assertIn("10 mg", answer("All fields", data, [False] * 2, lang))
            self.assertEqual(len(TEXT[lang]), 12)
            self.assertEqual(len(ACTIONS[lang]), 8)

    def test_language_files(self):
        for pack in PACKS:
            self.assertGreater(
                (engine.ROOT / "tessdata" / (pack + ".traineddata")).stat().st_size, 100000
            )


class DesktopV5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        for font in (engine.ROOT / "fonts").glob("*.ttf"):
            QFontDatabase.addApplicationFont(str(font))
        cls.w = SehatGuruWindow()

    def setUp(self):
        self.w.practice()

    def test_language_and_pdf(self):
        w = self.w
        w.verify.click()
        w.next_row()
        w.verify.click()
        w.complete.click()
        with tempfile.TemporaryDirectory() as d:
            for n, lang in enumerate(CODES):
                w.output.setCurrentIndex(n)
                self.assertEqual(w.language.currentIndex(), n)
                self.assertTrue(w.savebtn.isEnabled())
                self.assertIn(LABELS[lang][0], w.summary.toPlainText())
                path = Path(d) / (lang + ".pdf")
                export_pdf(path, w.rows, w.checks, w.src, lang)
                self.assertTrue(path.read_bytes().startswith(b"%PDF"))

    def test_disagreement_exports_marked_draft(self):
        w = self.w
        w.results(run_two(page_with(), page_with("Other")), "QWEN SIMULATION")
        self.assertFalse(w.edits[0].text())
        self.assertNotIn("Other", w.ocrtext.toPlainText())
        self.assertTrue(w.textbtn.isEnabled())
        for i in range(2):
            w.list.selectRow(i)
            w.verify.click()
        w.complete.click()
        self.assertTrue(w.savebtn.isEnabled())
        self.assertIn("PDF", w.export_status.text())

    def test_preview_and_review(self):
        w = self.w
        w.verify.click()
        original = w.image.tobytes()
        w.boost.click()
        self.assertTrue(w.boost.isChecked())
        w.boost.click()
        self.assertTrue(w.verify.isChecked())
        self.assertEqual(w.image.tobytes(), original)

    @classmethod
    def tearDownClass(cls):
        cls.w.close()
