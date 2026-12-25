"""Small, repeatable check of the separate full-page Qwen workflow."""

import json
import tempfile
from pathlib import Path
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from evaluate import run
from engine import ROOT, FIELDS, LocalError


def example_pages(folder):
    entries = []

    def page(lines, truth, kind="prescription", blur=False):
        name = f"demo_{len(entries)+1}.png"
        im = Image.new("RGB", (1240, 1060), "white")
        draw = ImageDraw.Draw(im)
        title = ImageFont.load_default(size=48)
        body = ImageFont.load_default(size=33)
        if lines:
            draw.text((54, 50), lines[0], font=title, fill="#143942")
            draw.line((54, 136, 1180, 136), fill="#218378", width=3)
            for i, line in enumerate(lines[1:]):
                draw.text((58, 205 + 70 * i), line, fill="#26363a", font=body)
            draw.text(
                (58, 960),
                "FICTIONAL DEMO ONLY  /  NO PATIENT  /  NEVER USE FOR TREATMENT",
                fill="#6d5252",
                font=ImageFont.load_default(size=24),
            )
        if blur:
            im = im.resize((620, 530)).filter(ImageFilter.GaussianBlur(0.85))
        im.save(folder / name)
        entries.append(dict(image=name, kind=kind, rows=truth))

    def row(*values):
        return dict(zip(FIELDS, values, strict=True))

    page(
        ["Prescription  |  Rx 01", "Demo-A  10 mg", "1 tablet   once daily   morning   3 days"],
        [row("Demo-A", "10 mg", "1 tablet", "once daily", "morning", "3 days")],
    )
    page(
        ["Prescription  |  Rx 02", "Sample-B cream", "twice daily", "", "Example-C  25 mg"],
        [
            row("Sample-B cream", "", "", "twice daily", "", ""),
            row("Example-C", "25 mg", "", "", "", ""),
        ],
    )
    page(
        [
            "Prescription  |  Rx 03",
            "Unit-D  0.5 mg",
            "1 tablet   once daily   evening   2 days",
            "",
            "Unit-E  5 mg",
            "1 tablet   once daily   morning   4 days",
        ],
        [
            row("Unit-D", "0.5 mg", "1 tablet", "once daily", "evening", "2 days"),
            row("Unit-E", "5 mg", "1 tablet", "once daily", "morning", "4 days"),
        ],
    )
    page(
        ["Prescription  |  Rx 04", "Sample-F  20 mg", "1 tablet   once daily   5 days"],
        [row("Sample-F", "20 mg", "1 tablet", "once daily", "", "5 days")],
        blur=True,
    )
    page(["Library inventory", "20 notebooks", "3 pencils", "5 folders"], [], "other")
    page([], [], "unreadable")
    file = folder / "labels.json"
    file.write_text(json.dumps(entries, indent=2), encoding="utf-8")
    return file


def summarize(result):
    lines = [
        "Sehat Guru  |  Qwen page check",
        "Six artificial pages including four typed prescriptions, one unrelated page and one blank.",
        "A blank is rejected locally. No handwritten pages are scored. This is a software check.",
        "",
        "Field                  Match    Extra/wrong     Missed       F1",
    ]
    for field, stats in result["metrics"].items():
        f1 = "n/a" if stats["f1"] is None else f'{stats["f1"]:.1%}'
        lines.append(f'{field:<20}{stats["tp"]:>8}{stats["fp"]:>15}{stats["fn"]:>11}{f1:>10}')
    lines += [
        "",
        "Each non-name field is paired with its medicine. A wrong value may count as",
        "both extra and missed. Extra outputs can include transcription, formatting or",
        "association errors. Do not interpret these counts as a pure hallucination rate.",
        "Look at name, strength and timing separately. Report omissions as well as extra fields.",
        "See the JSON for document categories and processing time.",
    ]
    lines.extend(["", "Name comparison         Match    Extra/wrong     Missed"])
    for view, fields in result.get("by_view", {}).items():
        stats = fields["name"]
        lines.append(f'{view:<20}{stats["tp"]:>8}{stats["fp"]:>15}{stats["fn"]:>11}')
    lines.append("Skipped reads count as empty. See results.json for each field by view.")
    return "\n".join(lines)


if __name__ == "__main__":
    out = ROOT.parent / ("Qwen_check_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    out.mkdir()
    try:
        run(example_pages(out), out / "results.json")
        message = summarize(json.loads((out / "results.json").read_text()))
        print(message)
        (out / "summary.txt").write_text(message, encoding="utf-8")
        print("Saved report in", out)
    except (OSError, ValueError, LocalError) as error:
        raise SystemExit("Page check stopped. " + str(error))
