"""Start Sehat Guru. Run this file from VS Code or use the Windows launcher."""

import sys
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QFontDatabase
from engine import ROOT
from window import SehatGuruWindow
from ui_style import STYLE


def create():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app = QApplication(sys.argv)
    for font in (ROOT / "fonts").glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(font))
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setApplicationName("Sehat Guru")
    window = SehatGuruWindow()
    screen = app.primaryScreen().availableGeometry()
    window.resize(min(1280, screen.width() - 30), min(820, screen.height() - 55))
    window.split.splitterMoved.connect(lambda *_: window.fit())
    window.show()
    QTimer.singleShot(0, window.fit)
    return app, window


if __name__ == "__main__":
    app, w = create()
    sys.exit(app.exec_())
