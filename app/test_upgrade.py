import unittest, tempfile, json
from unittest.mock import patch
from pathlib import Path
from PIL import Image
from engine import ROOT
from word_cnn import rank_cnn, metrics
from page_check import example_pages, summarize, run


class UpgradeTests(unittest.TestCase):
    def test_rank(self):
        crop = Image.open(ROOT / "demo" / "practice.png").crop((170, 465, 395, 535))
        match = rank_cnn(crop)
        self.assertEqual(len(match), 3)
        self.assertTrue(1 >= match[0][1] >= match[1][1] >= match[2][1] >= 0)
        self.assertRaises(ValueError, rank_cnn, Image.new("L", (150, 50), 255))
        info = metrics()
        self.assertEqual(info["export_mismatches"], 0)
        self.assertEqual(info["test"]["total"], 747)
        self.assertAlmostEqual(info["test"]["accuracy"], info["test"]["correct"] / 747)

    def test_page_check(self):
        with tempfile.TemporaryDirectory() as d:
            path = example_pages(Path(d))
            examples = json.loads(path.read_text())
            self.assertEqual(len(examples), 6)
            for e in examples:
                for row in e["rows"]:
                    row.update(flags=[], unclear=False)
            examples[1]["rows"][0]["timing"] = "invented"
            result = path.parent / "results.json"
            with patch("evaluate.check"), patch("evaluate.analyze", side_effect=examples):
                run(path, result)
            output = json.loads(result.read_text())
            self.assertEqual(output["metrics"]["timing"]["fp"], 1)
            self.assertEqual(output["metrics"]["timing"]["fn"], 0)
            self.assertIn("Extra/wrong", summarize(output))
