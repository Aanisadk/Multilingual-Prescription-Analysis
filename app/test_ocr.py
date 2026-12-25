import io, time, unittest
from pathlib import Path
from PIL import Image
from ocr import analyze, detect_language, intent, parse_tsv, get_image, response, executable

ROOT = Path(__file__).parent


class IndependentTests(unittest.TestCase):
    def test_codepoint_and_intent(self):
        self.assertEqual(detect_language("বাংলায় পরীক্ষা বলো"), "bn")
        self.assertEqual(detect_language("हिंदी में बताइए"), "hi")
        self.assertEqual(detect_language("What test is written?", "bn"), "en")
        self.assertEqual(intent("Which tests?"), "test")
        self.assertEqual(intent("ডোজ কখন?"), "timing")

    def test_abstention(self):
        h = "level\tpage_num\tblock_num\tpar_num\tline_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        s = h + "5\t1\t1\t1\t1\t5\t5\t8\t8\t91\tTiming\n5\t1\t1\t1\t1\t12\t5\t9\t8\t44\t40 mg\n"
        spans = parse_tsv(s)
        self.assertEqual(spans[0].safe, "Timing ▧")
        self.assertNotIn("40 mg", response(spans, "", "en", True)[0])
        self.assertIn("unreadable", response(spans, "", "en", True)[0])

    def test_medical_safety(self):
        result = response([], "Can I take a medicine for a rash?", "en", True)[0]
        self.assertIn("cannot diagnose", result)
        self.assertIn("No live price", response([], "price", "en", True)[0])

    @unittest.skipUnless(executable(), "Tesseract not installed")
    def test_blank(self):
        self.assertFalse(analyze(get_image(ROOT / "demo" / "blank.png"), "eng")[0])

    @unittest.skipUnless(executable(), "Tesseract not installed")
    def test_language_images(self):
        rows = []
        for name, lang, sample in [
            ("printed", "eng", "Example"),
            ("bengali", "ben", "ওষুধ"),
            ("hindi", "hin", "डॉक्टर"),
        ]:
            evidence = get_image(ROOT / "demo" / ("fictional_" + name + ".png"))
            then = time.perf_counter()
            spans, p = analyze(evidence, lang)
            rows.append((p, round(time.perf_counter() - then, 3), len(spans)))
            self.assertIn(sample, " ".join(s.source for s in spans))
        print("\nFunctional demo results (not benchmark accuracy):", rows)


if __name__ == "__main__":
    unittest.main(verbosity=2)
