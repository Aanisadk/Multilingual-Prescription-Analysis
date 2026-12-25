"""Typeset a deterministic fictional input sheet for OCR tests."""

from PyQt5.QtGui import QImage, QPainter, QFont, QColor, QPen
from PyQt5.QtWidgets import QApplication
from engine import ROOT, practice_data

app = QApplication([])
image = QImage(1160, 1390, QImage.Format_RGB32)
image.fill(QColor("#fffefb"))
p = QPainter(image)
p.setRenderHint(QPainter.Antialiasing)
ink = "#142f3b"
teal = "#087962"
grey = "#54646b"


def label(x, y, text, sz=32, color=ink, bold=False):
    f = QFont("DejaVu Sans")
    f.setPixelSize(sz)
    f.setBold(bold)
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(x, y, text)


def line(y):
    p.setPen(QPen(QColor("#d8dfdf"), 3))
    p.drawLine(82, y, 1078, y)


p.fillRect(0, 0, 1160, 20, QColor(teal))
label(82, 130, "Rx", 65, teal, True)
label(228, 123, "SEHAT GURU", 33, ink, True)
label(849, 121, "SAMPLE  01", 31, teal, True)
line(185)
label(82, 300, "Prescription", 68, ink, True)
label(82, 372, "Fictional medicines for a classroom exercise", 36, grey)
for i, row in enumerate(practice_data()["rows"]):
    y = 518 + i * 328
    label(82, y, "0" + str(i + 1), 37, teal, True)
    label(180, y, row["name"] + "   " + row["strength"], 49, ink, True)
    label(180, y + 88, row["dose"] + "     " + row["frequency"], 42)
    label(180, y + 165, row["timing"] + "     " + row["duration"], 42)
    line(y + 237)
label(82, 1206, "FOR SOFTWARE TESTING ONLY", 35, teal, True)
label(82, 1275, "No real patient. Never use this sheet for treatment.", 33, grey)
p.end()
assert image.save(str(ROOT / "demo" / "practice.png"))
