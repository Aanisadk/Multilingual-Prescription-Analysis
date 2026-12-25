import os, unittest, json, base64, tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SEHAT_SESSION_ONLY"] = "1"
import engine as e
from ocr import get_image, Span, display_ocr, handwriting
from readback import answer
from evaluate import compare, scores, run
from export_report import export_pdf
from main import create
from PyQt5.QtTest import QTest
from PyQt5.QtCore import Qt

DEMO = e.ROOT / "demo"


def fake():
    return json.loads((DEMO / "practice.json").read_text())


def simulate(route, data=None, timeout=8):
    if route == "tags":
        return {"models": [{"name": "qwen3.5:4b"}]}
    if route == "show":
        return {"capabilities": ["vision"]}
    content = fake()["page" if "images" in data["messages"][0] else "output"]
    return {"done": True, "message": {"content": json.dumps(content)}}


def five_rows():
    data = e.practice_data()
    last = dict(
        data["rows"][0],
        name="Example cream",
        strength="",
        dose="",
        timing="",
        duration="",
        frequency="twice daily",
        evidence="Example cream twice daily",
    )
    data["rows"] = data["rows"] * 2 + [last]
    data["lines"].append(last["evidence"])
    return data


class Lab(unittest.TestCase):
    def test_non_rx(self):
        with patch("engine.check"), patch(
            "engine.chat", return_value={"kind": "other", "lines": []}
        ) as fn:
            self.assertEqual(e.analyze(get_image(DEMO / "practice.png"))["rows"], [])
            self.assertEqual(fn.call_count, 1)

    def test_empty(self):
        self.assertEqual(e.analyze(get_image(DEMO / "blank.png"))["kind"], "unreadable")

    def test_vision_only(self):
        with patch(
            "engine.call", side_effect=[simulate("tags"), {"capabilities": ["completion"]}]
        ):
            self.assertRaises(e.LocalError, e.check)
        with patch(
            "engine.call",
            side_effect=[simulate("tags"), {"capabilities": ["vision"], "remote_host": "remote"}],
        ):
            self.assertRaises(e.LocalError, e.check)

    def test_model_contract(self):
        with patch("engine.call", side_effect=simulate) as fn:
            self.assertEqual(e.analyze(get_image(DEMO / "practice.png")), e.practice_data())
            msg = fn.call_args_list[2].args[1]["messages"][0]
            self.assertTrue(base64.b64decode(msg["images"][0]).startswith(b"\x89PNG"))
            self.assertNotIn("images", fn.call_args_list[3].args[1]["messages"][0])

    def test_invented_strength(self):
        f = fake()
        f["output"]["medicines"][0]["strength"] = "50 mg"
        r = e.prepare(f["page"], f["output"])["rows"]
        self.assertEqual(r[0]["strength"], "")
        self.assertFalse(e.ready(r, [True, True]))
        self.assertFalse(e.supported("5 mg", "0.5 mg"))
        self.assertFalse(e.supported("5 mg", "25 mg"))

    def test_unknown_evidence(self):
        f = fake()
        f["output"]["medicines"][0]["evidence"] = "Imaginary line"
        r = e.prepare(f["page"], f["output"])["rows"][0]
        self.assertTrue(r["unclear"])
        self.assertFalse(r["name"])

    def test_schema(self):
        f = fake()
        del f["output"]["medicines"][0]["unclear"]
        self.assertRaises(ValueError, e.prepare, f["page"], f["output"])
        with patch("engine.call", return_value={"done": True, "done_reason": "length"}):
            self.assertRaises(e.LocalError, e.chat, "test", e.PAGE)

    def test_field_metrics(self):
        rows = e.practice_data()["rows"]
        m = compare(rows, list(reversed(rows)))
        self.assertEqual(scores(m["whole_row"])["f1"], 1)
        m = compare(rows, rows[:1])
        self.assertEqual(m["dose"]["fn"], 1)
        m = compare(rows, rows + rows[:1])
        self.assertEqual(m["name"]["fp"], 1)
        m = compare(rows, [dict(rows[0], strength="20 mg"), dict(rows[1], strength="10 mg")])
        self.assertEqual(m["strength"]["tp"], 0)

    def test_eval(self):
        with tempfile.TemporaryDirectory() as folder, patch("engine.call", side_effect=simulate):
            p = Path(folder) / "out.json"
            run(DEMO / "labels.json", p)
            self.assertNotIn("Nova-A", p.read_text())
            self.assertEqual(json.loads(p.read_text())["metrics"]["name"]["tp"], 2)

    def test_lookup(self):
        rows = e.practice_data()["rows"]
        draft = answer("Timing", rows, [False, True], "en")
        self.assertIn("Nova-A", draft)
        self.assertIn("Draft", draft)
        self.assertIn("Luma-B", answer("What’s the timing?", rows, [False, True], "en"))
        self.assertIn("Pending", draft)
        self.assertIn("ওষুধ", answer("ওষুধের নাম", rows, [True, True], "auto"))
        self.assertIn("दवा", answer("दवा का नाम", rows, [True, True], "auto"))
        self.assertNotIn("Nova-A", answer("Can I take this medicine?", rows, [True, True], "en"))

    def test_fifth_question(self):
        rows = five_rows()["rows"]

        def ask(q):
            return answer(q, rows, [False] * 5, "bn")

        result = ask("৫ নম্বর ওষুধটা দিনে কতবার লেখা আছে?")
        self.assertIn("#5", result)
        self.assertNotIn("#1", result)
        self.assertIn("twice daily", result)
        self.assertIn("অসম্পূর্ণ", result)
        self.assertNotIn("twice daily", ask("Medicine names"))
        self.assertIn("পাওয়া যায়নি", ask("All fields"))
        self.assertNotIn("Nova-A", ask("What is the dose of UnknownDrug?"))
        self.assertNotIn("Nova-A", ask("Newdrug এর ডোজ কী?"))
        self.assertNotIn("Nova-A", ask("৯ নম্বরের ডোজ কী?"))
        self.assertNotIn("Nova-A", ask("Nova-A এর পার্শ্বপ্রতিক্রিয়া কী?"))

    def test_time_filter(self):
        rows = e.practice_data()["rows"]
        result = answer("সকালে কোন ওষুধ লেখা আছে?", rows, [False, False], "bn")
        self.assertIn("Nova-A", result)
        self.assertNotIn("Luma-B", result)
        self.assertNotIn("Nova-A", answer("রাতে কোন ওষুধ লেখা আছে?", rows, [False, False], "bn"))
        self.assertIn("evening", answer("What is the timing for #2?", rows, [False, False], "en"))

    def test_model_cannot_write_answer(self):
        rows = e.practice_data()["rows"]
        with patch("engine.check"), patch(
            "engine.chat", return_value={"row": 2, "kind": "duration", "extra": "arbitrary text"}
        ):
            result = answer("length of course?", rows, [False] * 2, "en", True)
        self.assertIn("2 days", result)
        self.assertNotIn("arbitrary text", result)
        self.assertNotIn("Nova-A", result)

    def test_ocr_mask(self):
        spans = [Span("unreliable words", "▧ ▧", (15, 21), (), "page")]
        self.assertIn("[unclear]", display_ocr(spans))
        self.assertIn("Poor reading", display_ocr(spans))
        self.assertNotIn("unreliable words", display_ocr(spans))
        self.assertIn("unreliable words", display_ocr(spans, True))

    def test_handwriting_response(self):
        with patch("engine.check"), patch(
            "engine.chat", return_value={"lines": ["Demo [?]", "line two"]}
        ) as chat:
            self.assertEqual(handwriting(get_image(DEMO / "practice.png")), "Demo [?]\nline two")
            self.assertLessEqual(max(chat.call_args.args[2].size), 1500)

    def test_classifier(self):
        self.assertRaises(ValueError, e.rank_word, get_image(DEMO / "blank.png"))
        hits = e.rank_word(get_image(DEMO / "practice.png").crop((170, 465, 395, 535)))
        self.assertEqual(len(hits), 3)
        self.assertGreaterEqual(hits[0][1], hits[1][1])


class Desktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app, cls.w = create()

    def setUp(self):
        self.w.practice()
        self.app.processEvents()

    def test_review(self):
        w = self.w
        self.assertTrue(w.savebtn.isEnabled())
        w.verify.click()
        w.next_row()
        w.verify.click()
        self.assertTrue(w.savebtn.isEnabled())
        w.complete.click()
        self.assertTrue(w.savebtn.isEnabled())
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "sample.pdf"
            for lang in ["en", "bn", "hi"]:
                export_pdf(p, w.rows, w.checks, w.src, lang)
                self.assertTrue(p.read_bytes().startswith(b"%PDF"))
            w.edits[0].setFocus()
            w.edits[0].selectAll()
            QTest.keyClick(w.edits[0], Qt.Key_Backspace)
            self.assertTrue(w.savebtn.isEnabled())
            self.assertTrue(w.verify.isEnabled())
            self.assertFalse(w.verify.isChecked())
            self.assertFalse(w.complete.isChecked())
            export_pdf(p, w.rows, w.checks, w.src, "en")
            self.assertTrue(p.read_bytes().startswith(b"%PDF"))

    def test_review_with_gaps(self):
        w = self.w
        w.results(five_rows(), "QWEN SIMULATION")
        w.list.selectRow(4)
        self.assertTrue(w.verify.isEnabled())
        QTest.mouseClick(w.verify, Qt.LeftButton)
        self.assertTrue(w.checks[4])
        w.tabs.setCurrentIndex(1)
        self.assertTrue(w.complete.isEnabled())
        QTest.mouseClick(w.complete, Qt.LeftButton)
        self.assertTrue(w.complete.isChecked())
        w.language.setCurrentIndex(1)
        self.assertIn("অসম্পূর্ণ", w.summary.toPlainText())
        w.tabs.setCurrentIndex(2)
        w.lang.setCurrentIndex(2)
        w.question.setText("৫ নম্বর ওষুধটা কতবার?")
        QTest.keyClick(w.question, Qt.Key_Return)
        self.assertIn("twice daily", w.history.toPlainText())
        self.assertNotIn("Nova-A", w.history.toPlainText())
        w.tabs.setCurrentIndex(0)
        for i in range(4):
            w.list.selectRow(i)
            w.verify.click()
        w.list.selectRow(4)
        self.assertTrue(w.verify.isChecked())
        self.assertTrue(all(w.checks))
        self.assertTrue(w.savebtn.isEnabled())
        self.assertIn("5", w.export_status.text())
        self.assertFalse(w.rows[4]["timing"])

    def test_selected_line_is_separate(self):
        w = self.w
        w.tabs.setCurrentIndex(4)
        w.crop((0.1, 0.1, 0.7, 0.25))
        self.assertIsNotNone(w.region)
        with patch("window.handwriting", return_value="Unverified word") as fn:
            w.handbtn.click()
            for _ in range(100):
                QTest.qWait(20)
                if not w.busy():
                    break
            self.assertFalse(w.busy())
            self.assertIs(fn.call_args.args[0], w.region)
        self.assertEqual(w.ocrtext.toPlainText(), "Unverified word")
        self.assertEqual(w.rows, e.practice_data()["rows"])
        w.reset_region()
        self.assertIsNone(w.region)
        w.tabs.setCurrentIndex(3)
        w.crop((0, 0, 0.7, 0.85))
        self.assertEqual(w.ranks.rowCount(), 0)
        self.assertIn("several lines", w.cropinfo.text())

    def test_clear_and_load(self):
        w = self.w
        w.verify.click()
        w.load(DEMO / "blank.png")
        self.assertFalse(w.rows)
        self.assertFalse(w.verify.isEnabled())

    def test_ensemble_filter(self):
        w = self.w
        w.tabs.setCurrentIndex(3)
        w.algorithm.setCurrentIndex(0)
        self.assertEqual(w.accuracy.text(), "90.63%")
        self.assertIn("628 / 646", w.filtered.text())
        w.show_ranking([("Demo", 0.49)])
        self.assertEqual(w.ranks.rowCount(), 0)
        w.show_ranking([("Demo", 0.50)])
        self.assertEqual(w.ranks.rowCount(), 1)
        self.assertEqual(w.rows, e.practice_data()["rows"])
        w.algorithm.setCurrentIndex(1)
        self.assertTrue(w.filtered.isHidden())
        w.algorithm.setCurrentIndex(0)

    def test_two_classifiers(self):
        from word_cnn import metrics

        w = self.w
        w.tabs.setCurrentIndex(3)
        w.algorithm.setCurrentIndex(0)
        self.assertEqual(w.accuracy.text(), f"{metrics()['test']['accuracy']:.2%}")
        w.crop((0.14, 0.33, 0.34, 0.385))
        for _ in range(350):
            QTest.qWait(20)
            if not w.busy():
                break
        self.assertFalse(w.busy())
        self.assertIn(w.ranks.rowCount(), [0, 3])
        w.algorithm.setCurrentIndex(1)
        for _ in range(350):
            QTest.qWait(20)
            if not w.busy():
                break
        self.assertFalse(w.busy())
        self.assertEqual(w.accuracy.text(), "72.29%")
        self.assertEqual(w.ranks.rowCount(), 3)
        self.assertIn("/77", w.ranks.item(0, 2).text())
        w.clear()
        w.algorithm.setCurrentIndex(0)
        self.assertFalse(w.busy())
        self.assertIsNone(w.last_crop)

    def test_async_live(self):
        w = self.w
        with patch("engine.call", side_effect=simulate):
            w.go.click()
            self.assertFalse(w.rows)
            for _ in range(250):
                QTest.qWait(20)
                if not w.busy():
                    break
            self.assertFalse(w.busy())
            self.assertIn("QWEN", w.src)
            self.assertEqual(len(w.rows), 2)

    @classmethod
    def tearDownClass(cls):
        cls.w.close()
