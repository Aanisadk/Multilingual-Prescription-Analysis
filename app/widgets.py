"""Widgets shared by the different tabs."""

from PyQt5.QtCore import Qt, pyqtSignal, QRect
from PyQt5.QtWidgets import (
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView,
    QPlainTextEdit,
    QRubberBand,
    QSizePolicy,
)


def label(txt="", style="", wrap=False):
    a = QLabel(txt)
    a.setTextFormat(Qt.PlainText)
    a.setObjectName(style)
    a.setWordWrap(wrap)
    if wrap:
        a.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    return a


def button(text, func, style=""):
    b = QPushButton(text)
    b.setObjectName(style)
    b.clicked.connect(lambda _=False: func())
    b.setCursor(Qt.PointingHandCursor)
    return b


def row(*widgets):
    h = QHBoxLayout()
    h.setSpacing(8)
    for w in widgets:
        if w is None:
            h.addStretch()
        else:
            h.addWidget(w)
    return h


def stack(w, pad=0, space=10):
    v = QVBoxLayout(w)
    v.setContentsMargins(pad, pad, pad, pad)
    v.setSpacing(space)
    return v


def note():
    t = QPlainTextEdit()
    t.setReadOnly(True)
    return t


def table(headers):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(39)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.setWordWrap(False)
    return t


def populate(t, rows):
    t.blockSignals(True)
    t.setRowCount(len(rows))
    for i, values in enumerate(rows):
        for j, v in enumerate(values):
            item = QTableWidgetItem(v)
            item.setToolTip(v)
            item.setTextAlignment(Qt.AlignCenter)
            t.setItem(i, j, item)
    t.blockSignals(False)


class Sheet(QLabel):
    """Convert a drag on the preview into relative crop coordinates."""

    cropped = pyqtSignal(tuple)

    def __init__(self):
        super().__init__()
        self.setAlignment(Qt.AlignCenter)
        self.setCursor(Qt.CrossCursor)
        self.origin = None
        self.band = QRubberBand(QRubberBand.Rectangle, self)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.origin = e.pos()
            self.band.setGeometry(QRect(self.origin, self.origin))
            self.band.show()

    def mouseMoveEvent(self, e):
        if self.origin is not None:
            self.band.setGeometry(
                QRect(self.origin, e.pos()).normalized().intersected(self.rect())
            )

    def mouseReleaseEvent(self, e):
        if self.origin is None:
            return
        r = QRect(self.origin, e.pos()).normalized().intersected(self.rect())
        self.origin = None
        if r.width() > 14 and r.height() > 6:
            self.cropped.emit(
                (
                    r.x() / self.width(),
                    r.y() / self.height(),
                    (r.right() + 1) / self.width(),
                    (r.bottom() + 1) / self.height(),
                )
            )
        else:
            self.band.hide()
