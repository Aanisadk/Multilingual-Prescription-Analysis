"""Recent results. No source image, path or raw OCR in the saved file."""

from datetime import datetime
import json
import os
from pathlib import Path
import tempfile
import uuid

from PyQt5.QtWidgets import QDialog, QVBoxLayout, QListWidget, QFileDialog, QMessageBox, QCheckBox
from widgets import label, button, row, note
from readback import describe, TEXT
from languages import REPORT
from export_report import export_pdf


class Archive:
    def __init__(self, folder=None, protector=None):
        self.entries = []
        self.path = None
        self.enabled = True
        self.problem = ""
        try:
            if folder is None:
                if os.name != "nt" or os.getenv("SEHAT_SESSION_ONLY") == "1":
                    return
                import win32crypt

                protector = win32crypt
                folder = Path(os.environ["LOCALAPPDATA"]) / "SehatGuru"
            if protector is None:
                return
            self.protector = protector
            folder.mkdir(parents=True, exist_ok=True)
            self.path = folder / "history.dat"
            if self.path.exists():
                encrypted = self.path.read_bytes()
                _, plain = protector.CryptUnprotectData(encrypted, None, None, None, 1)
                obj = json.loads(plain)
                if obj["version"] != 1 or not isinstance(obj["entries"], list):
                    raise ValueError("Unexpected history format")
                self.entries = obj["entries"][:25]
                self.enabled = obj["enabled"]
        except Exception:
            self.path = None
            self.problem = "Earlier history unavailable. This session stays in memory."

    def commit(self):
        if self.path is None:
            return
        try:
            payload = {"version": 1, "enabled": self.enabled, "entries": self.entries}
            plain = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            encrypted = self.protector.CryptProtectData(plain, "Sehat Guru", None, None, None, 1)
            with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as tmp:
                tmp.write(encrypted)
            try:
                os.replace(tmp.name, self.path)
            finally:
                Path(tmp.name).unlink(missing_ok=True)
            self.problem = ""
        except Exception:
            self.problem = "Changes are only in memory. The previous file may still be on disk."

    def put(self, key, rows, checks, complete, source, chat):
        if not self.enabled:
            return key
        if key is None:
            key = uuid.uuid4().hex
        else:
            # A previously deleted session must not reappear after another click.
            if not any(e["key"] == key for e in self.entries):
                return key
        from engine import FIELDS

        keep = (*FIELDS, "edited", "unclear", "blocked", "page_conflict")
        saved = dict(
            key=key,
            time=datetime.now().strftime("%d %b %Y  %H:%M:%S"),
            source=source,
            rows=[{k: r[k] for k in keep if k in r} for r in rows],
            checks=list(checks),
            complete=complete,
            chat=chat[-12000:],
        )
        self.entries = [saved] + [e for e in self.entries if e["key"] != key][:24]
        self.commit()
        return key

    def remove(self, key=None):
        self.entries = [e for e in self.entries if key and e["key"] != key]
        self.commit()


class HistoryDialog(QDialog):
    def __init__(self, parent, archive, lang):
        super().__init__(parent)
        self.setWindowTitle("Sehat Guru  /  History")
        self.resize(720, 645)
        self.archive = archive
        self.lang = lang
        layout = QVBoxLayout(self)
        layout.addWidget(label("History", "title"))
        self.privacy = label("", "caption", True)
        layout.addWidget(self.privacy)
        self.remember = QCheckBox("Remember new results and Ask conversations")
        self.remember.setChecked(archive.enabled)
        self.remember.clicked.connect(self.toggle)
        layout.addWidget(self.remember)
        self.list = QListWidget()
        self.list.setMaximumHeight(154)
        self.list.currentRowChanged.connect(self.preview)
        layout.addWidget(self.list)
        self.details = note()
        layout.addWidget(self.details, 1)
        self.delete = button("Delete", lambda: self.remove(False))
        self.clear_all = button("Clear history", lambda: self.remove(True))
        self.pdf = button("Export PDF", self.export, "main")
        layout.addLayout(
            row(self.delete, self.clear_all, None, self.pdf, button("Close", self.accept))
        )
        self.refresh()

    def toggle(self, on):
        self.archive.enabled = on
        self.archive.commit()
        self.refresh()

    def refresh(self):
        a = self.archive
        where = (
            "Windows account storage. Anyone using this login can view these records."
            if a.path
            else "Session only. Records disappear when you exit."
        )
        self.privacy.setText(
            (a.problem or where)
            + "  Up to 25 searches with recent chat. No photos or filenames. PDF includes transcription only."
        )
        self.list.clear()
        for e in a.entries:
            self.list.addItem(f'{e["time"]}    ·    {e["source"]}    ·    {len(e["rows"])} rows')
        self.list.setCurrentRow(0 if a.entries else -1)
        self.preview(self.list.currentRow())

    def preview(self, index):
        valid = 0 <= index < len(self.archive.entries)
        self.delete.setEnabled(valid)
        self.clear_all.setEnabled(bool(self.archive.entries))
        self.pdf.setEnabled(valid)
        if not valid:
            self.details.setPlainText("No saved searches.")
            return
        e = self.archive.entries[index]
        if e["rows"]:
            content = describe(
                e["rows"], e["checks"], list(range(len(e["rows"]))), "all", self.lang
            )
            content += (
                "\n\n" + REPORT[self.lang][2] + " · " + TEXT[self.lang][3 if e["complete"] else 2]
            )
        elif e["source"] == "ASK":
            content = ""
            self.pdf.setEnabled(False)
        else:
            content = REPORT[self.lang][3]
        if e["chat"]:
            content += "\n\nAsk\n" + e["chat"]
        self.details.setPlainText(content.strip())

    def remove(self, all_records):
        title = "Remove all history?" if all_records else "Remove this search?"
        if (
            QMessageBox.question(
                self, "History", title, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            == QMessageBox.Yes
        ):
            self.archive.remove(
                None if all_records else self.archive.entries[self.list.currentRow()]["key"]
            )
            self.refresh()

    def export(self):
        e = self.archive.entries[self.list.currentRow()]
        path, _ = QFileDialog.getSaveFileName(
            self, "Save draft", "Sehat-Guru-history.pdf", "PDF (*.pdf)"
        )
        if path:
            try:
                export_pdf(
                    path if path.lower().endswith(".pdf") else path + ".pdf",
                    e["rows"],
                    e["checks"],
                    e["source"] + " · " + e["time"],
                    self.lang,
                    e["complete"],
                )
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, "PDF", str(exc))
