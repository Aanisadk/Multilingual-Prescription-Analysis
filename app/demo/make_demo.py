from PIL import Image, ImageDraw, ImageFont
from pathlib import Path

ROOT = Path(__file__).parent


def font(path, size):
    return ImageFont.truetype(path, size)


# Used only to regenerate the supplied OCR test pages on a Linux machine.
base = "/usr/share/fonts/truetype/"
normal = base + "dejavu/DejaVuSans.ttf"
bold = base + "dejavu/DejaVuSans-Bold.ttf"


def make(name, lines, langfont=normal, ui=None):
    im = Image.new("RGB", (1100, 1410), "#fbfcfa")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 1100, 16), fill="#17775f")
    for i, (t, f, sz, y, c) in enumerate(
        ui
        or [
            ("SEHAT GURU  /  DEMO IMAGE", bold, 37, 104, "#16715e"),
            ("Fictional prescription", bold, 53, 174, "#20312e"),
            ("COLLEGE DEMO   •   NOT FOR MEDICAL USE", bold, 24, 254, "#626f66"),
        ]
    ):
        d.text((88, y), t, fill=c, font=font(f, sz))
    d.line((89, 318, 1010, 318), fill="#cedbd3", width=3)
    for i, t in enumerate(lines):
        d.text((91, 396 + 95 * i), t, fill="#202926", font=font(langfont, 52 if ui else 38))
    d.line((89, 1050, 1010, 1050), fill="#cedbd3", width=3)
    if not ui:
        d.text(
            (91, 1105),
            "No real patient, prescriber, or medication.",
            fill="#5e6d66",
            font=font(normal, 28),
        )
    im.save(ROOT / name)


make(
    "fictional_printed.png",
    [
        "Medicine: EXAMPLE-A (fictional)",
        "Strength: intentionally not provided",
        "Timing: verify with the prescriber",
        "Test: Example screening only",
        "Notes: practice reading this page",
    ],
)
f = base + "noto/NotoSansBengali-Regular.ttf"
make(
    "fictional_bengali.png",
    ["ওষুধ: নমুনা মাত্র", "সময়: ডাক্তারের কাছে জানুন", "পরীক্ষা: নমুনা পরীক্ষা"],
    f,
    [
        ("কল্পিত প্রেসক্রিপশন", f, 60, 130, "#16715e"),
        ("শুধু অনুশীলনের জন্য", f, 40, 240, "#626f66"),
    ],
)
f = base + "noto/NotoSansDevanagari-Regular.ttf"
make(
    "fictional_hindi.png",
    ["दवा: केवल उदाहरण", "समय: डॉक्टर से पुष्टि करें", "जांच: नमूना जांच"],
    f,
    [("काल्पनिक पर्चा", f, 65, 130, "#16715e"), ("केवल अभ्यास के लिए", f, 40, 240, "#626f66")],
)
Image.new("RGB", (750, 1000), "white").save(ROOT / "blank.png")
