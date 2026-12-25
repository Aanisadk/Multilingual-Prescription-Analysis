"""Compare four ways of preparing fictional printed pages for Tesseract."""

import csv
import io
import json
import random
import statistics
from ocr import analyze, get_image
import sys
from datetime import datetime
from pathlib import Path
from time import perf_counter_ns
import numpy as np
import PIL
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
from ocr import enhance, run_tesseract, ROOT


def sample(i, style):
    # The same lines are used in all three versions of each page.
    names = ["Demo-A", "Sample-B", "Nova-C", "Luma-D", "Unit-E", "Trial-F"]
    strengths = ["0.5 mg", "5 mg", "10 mg", "20 mg", "2.5 mg", "50 mg"]
    lines = ["Fictional training page " + str(i + 1)]
    for j in range(3):
        k = (i + 2 * j) % len(names)
        strength = strengths[(i * 3 + j) % 6]
        period = ["morning", "evening", "night"][(i + j) % 3]
        lines.append(f"{names[k]}   {strength}   {1+j} units   {period}   {i+j+1} days")
    img = Image.new("L", (1536, 480), 255)
    font = ImageFont.truetype(str(ROOT / "fonts/NotoSans-Regular.ttf"), [32, 40, 48][i % 3])
    pen = ImageDraw.Draw(img)
    for n, t in enumerate(lines):
        pen.text((65, 22 + n * 108), t, font=font, fill=36)
    if style == "shadow":
        x = np.linspace(0, 1, img.width)
        shade = 1 - 0.64 * np.exp(-(((x - (0.26 + 0.08 * (i % 6))) / 0.22) ** 2))
        img = Image.fromarray((np.asarray(img) * shade).astype("uint8"))
    if style == "blur":
        img = img.resize((512, 160), Image.Resampling.LANCZOS)
        img = img.filter(ImageFilter.GaussianBlur(1.05)).resize(
            (1536, 480), Image.Resampling.BICUBIC
        )
    return img, " ".join(" ".join(lines).split())


def local_mean(a, radius):
    p = np.pad(a, radius, mode="reflect")
    table = np.pad(p, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    w = 2 * radius + 1
    return (table[w:, w:] - table[:-w, w:] - table[w:, :-w] + table[:-w, :-w]) / (w * w)


def sauvola(img):
    pixels = np.asarray(img, dtype=np.float64)
    mean = local_mean(pixels, 15)
    sd = np.sqrt(np.maximum(0, local_mean(pixels**2, 15) - mean**2))
    threshold = mean * (1 + 0.2 * (sd / 128 - 1))
    return Image.fromarray(np.where(pixels > threshold, 255, 0).astype("uint8"))


def distance(a, b):
    # One row of the edit distance table is enough for the next row.
    last = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        row = [i]
        for j, y in enumerate(b, 1):
            row.append(min(row[-1] + 1, last[j] + 1, last[j - 1] + (x != y)))
        last = row
    return last[-1]


def printed_text(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    text = run_tesseract(["stdin", "stdout", "-l", "eng", "--psm", "6"], buf.getvalue())
    return " ".join(text.split())


def study(folder, count=12):
    folder.mkdir(exist_ok=True, parents=True)
    methods = {
        "Gray": lambda x: x,
        "Stretch": ImageOps.autocontrast,
        "App": lambda x: enhance(x, 1536),
        "Sauvola": sauvola,
    }
    rng = random.Random(802)
    results = []
    printed_text(sample(0, "clean")[0])
    pages = [(i, s) for i in range(count) for s in ("clean", "shadow", "blur")]
    rng.shuffle(pages)
    for i, style in pages:
        source, truth = sample(i, style)
        order = list(methods)
        rng.shuffle(order)
        for name in order:
            t = perf_counter_ns()
            img = methods[name](source)
            u = perf_counter_ns()
            text = printed_text(img)
            v = perf_counter_ns()
            results.append(
                dict(
                    page=i + 1,
                    style=style,
                    method=name,
                    prepare_ms=(u - t) / 1e6,
                    ocr_ms=(v - u) / 1e6,
                    total_ms=(v - t) / 1e6,
                    chars=len(truth),
                    edits=distance(truth, text),
                    reference=truth,
                    recognized=text,
                )
            )
        print("Page", i + 1, style, flush=True)
    with (folder / "printed.csv").open("w", newline="", encoding="utf-8") as f:
        out = csv.DictWriter(f, fieldnames=results[0].keys())
        out.writeheader()
        out.writerows(results)
    stats = {}
    for method in methods:
        group = [r for r in results if r["method"] == method]
        item = {
            k: statistics.median(r[k] for r in group)
            for k in ("prepare_ms", "ocr_ms", "total_ms")
        }
        for style in ("clean", "shadow", "blur", "all"):
            selected = [r for r in group if style == "all" or r["style"] == style]
            errors = sum(r["edits"] for r in selected)
            chars = sum(r["chars"] for r in selected)
            item[style] = dict(
                edits=errors,
                chars=chars,
                cer=errors / chars,
                exact=sum(r["edits"] == 0 for r in selected),
            )
        stats[method] = item
    stats["versions"] = [
        sys.version.split()[0],
        PIL.__version__,
        np.__version__,
        run_tesseract(["--version"]).splitlines()[0],
    ]
    (folder / "printed.json").write_text(json.dumps(stats, indent=2))
    return stats


def paired_test(folder):
    examples = [("printed", "eng"), ("bengali", "ben"), ("hindi", "hin")]
    rows = []
    for i in range(4):
        for j, (name, lang) in enumerate(examples):
            page = get_image(ROOT / "demo" / f"fictional_{name}.png")
            readings = {}
            row = {"run": i + 1, "language": lang}
            for workers in ([1, 2] if (i + j) % 2 == 0 else [2, 1]):
                start = perf_counter_ns()
                readings[workers] = analyze(page, lang, workers)
                row[f"workers_{workers}_ms"] = (perf_counter_ns() - start) / 1e6
            row["same"] = readings[1] == readings[2]
            rows.append(row)
            print(row, flush=True)
    (folder / "paired.json").write_text(json.dumps(rows, indent=2))
    for n in (1, 2):
        ms = statistics.median(row[f"workers_{n}_ms"] for row in rows)
        print(n, "worker(s), median", round(ms, 2), "ms")
    print("Equal results", sum(r["same"] for r in rows), "of", len(rows))


if __name__ == "__main__":
    folder = ROOT.parent / ("Image_test_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    for name, stats in study(folder).items():
        if name != "versions":
            print(name, round(stats["total_ms"], 2), "ms, CER", f'{stats["all"]["cer"]:.2%}')
    paired_test(folder)
    print("Printed examples only. Saved", folder)
