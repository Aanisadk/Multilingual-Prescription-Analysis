"""Desktop events, review state and image selection."""

import views
import json
from copy import deepcopy
from jobs import Job, LIMIT
import time
from pathlib import Path
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import (
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QFrame,
    QScrollArea,
    QTabWidget,
    QCheckBox,
    QDialog,
    QVBoxLayout,
    QFileDialog,
    QComboBox,
    QMessageBox,
    QSplitter,
)
from widgets import label, button, row, stack, note, populate, Sheet
from engine import ROOT, FIELDS, practice_data, analyze, check, rank_word, missing
from ocr import get_image, analyze as read_ocr
from readback import describe
from routing import Router
from records import Archive, HistoryDialog
from languages import pending_text, PENDING, REPORT
from ocr import display_ocr, handwriting, enhance
from languages import LANGS, CODES, PACKS, ACTIONS
from readback import LABELS, TEXT
from export_report import export_pdf
from word_cnn import rank_cnn, metrics as cnn_metrics


class SehatGuruWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Sehat Guru 8.0   /   Prescription Analyzer")
        self.resize(1280, 820)
        self.setMinimumSize(940, 510)
        self.router = Router()
        self.enhanced = None
        self.image_times = {}
        self.last_context = ""
        self.archive = Archive()
        self.private_session = not self.archive.enabled
        self.record_id = None
        self.last_topic = ""
        self.has_report = False
        self.job = None
        self.zoom = 1
        self.pic = None
        self.rows = []
        self.checks = []
        self.index = -1
        self.current = None
        self.src = ""
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.poll_job)
        self.build_window()
        self.practice()

    def build_window(self):
        base = QWidget()
        base.setObjectName("base")
        self.setCentralWidget(base)
        outer = stack(base, 0, 0)
        bar = QFrame()
        bar.setObjectName("bar")
        bh = QHBoxLayout(bar)
        bh.setContentsMargins(23, 12, 22, 12)
        bh.setSpacing(16)
        self.network = label("qwen3.5:4b   /   unchecked", "top")
        self.newbtn = button("New Search", self.new_search, "barBtn")
        self.pastbtn = button("History", self.open_history, "barBtn")
        self.pastbtn.setToolTip("Review or delete local results and recent chats")
        self.probe = button("Check Ollama", self.test_model, "barBtn")
        brand = label("Sehat Guru", "brand")
        brand.setToolTip(
            "A Multimodal Multilingual Artificial Intelligence Framework for Symptom Intelligence, Prescription Interpretation and Healthcare Data Analytics"
        )
        for w in (
            brand,
            label("8.0", "top"),
            self.newbtn,
            self.pastbtn,
            None,
            self.network,
            self.probe,
        ):
            if w is None:
                bh.addStretch()
            else:
                bh.addWidget(w)
        outer.addWidget(bar)
        self.split = QSplitter(Qt.Horizontal)
        self.split.setHandleWidth(14)
        self.split.setChildrenCollapsible(False)
        middle = QWidget()
        m = stack(middle, 16, 9)
        m.addWidget(self.split, 1)
        outer.addWidget(middle, 1)
        left = QFrame()
        left.setObjectName("card")
        left.setMinimumWidth(315)
        v = stack(left, 14, 10)
        self.split.addWidget(left)
        self.openbtn = button("Open image", self.browse)
        self.example = button("Practice", self.practice)
        v.addLayout(row(label("Source", "title"), None, self.example, self.openbtn))
        self.filename = label("", "caption")
        self.filename.setMinimumWidth(0)
        v.addWidget(self.filename)
        self.viewport = QScrollArea()
        self.viewport.setAlignment(Qt.AlignCenter)
        self.sheet = Sheet()
        self.sheet.cropped.connect(self.crop)
        self.viewport.setWidget(self.sheet)
        v.addWidget(self.viewport, 1)
        self.z = label("Fit", "caption")
        v.addLayout(
            row(
                button("−", lambda: self.changezoom(-0.5)),
                button("Fit", lambda: self.changezoom(0)),
                button("+", lambda: self.changezoom(0.5)),
                None,
                self.z,
                button("Clear", self.clear),
            )
        )
        self.boost = QCheckBox("Enhanced preview")
        self.boost.setToolTip("Preview only. Analysis always checks both images.")
        self.boost.toggled.connect(self.redraw)
        self.output = QComboBox()
        self.output.addItems(list(LANGS))
        self.output.setToolTip("Review, Timing, Ask and PDF language")
        v.addLayout(row(self.boost, None, self.output))
        self.go = button("Analyze with Qwen  ·  2 views", self.live, "main")
        self.go.setToolTip("Two visual reads. Pending if the time budget runs out.")
        self.go.setMinimumHeight(42)
        v.addWidget(self.go)
        self.image_info = label("", "caption", True)
        self.image_info.hide()
        v.addWidget(self.image_info)
        right = QFrame()
        right.setObjectName("card")
        self.split.addWidget(right)
        right.setMinimumWidth(555)
        self.split.setSizes([450, 760])
        panel = stack(right, 14, 10)
        self.tabs = QTabWidget()
        self.tabs.currentChanged.connect(lambda _: self.sheet.band.hide())
        panel.addWidget(self.tabs, 1)
        views.review_tab(self)
        views.timing_tab(self)
        views.questions_tab(self)
        views.lab_tab(self)
        views.ocr_tab(self)
        self.output.currentIndexChanged.connect(self.language.setCurrentIndex)
        self.lang.currentIndexChanged.connect(
            lambda n: self.language.setCurrentIndex(n - 1) if n else None
        )
        self.status = label("", "caption", True)
        m.addWidget(self.status)

    # Each tab has its own layout. Short laptop screens can scroll.
    def page(self, title):
        w = QWidget()
        self.tabs.addTab(w, title)
        sc = QScrollArea()
        sc.setStyleSheet("QScrollArea {background:white;border:0;}")
        sc.setWidgetResizable(True)
        body = QWidget()
        body.setStyleSheet("QWidget#body{background:white;}")
        body.setObjectName("body")
        sc.setWidget(body)
        stack(w).addWidget(sc)
        box = stack(body, 3, 10)
        box.setContentsMargins(3, 12, 7, 5)
        return box

    def set_path_method(self, method):
        self.router.algorithm = method
        self.clear_topic()

    def switch_language(self, index):
        lang = CODES[index]
        labels, actions = LABELS[lang], ACTIONS[lang]
        self.clear_topic()
        self.output.setCurrentIndex(index)
        self.lang.setCurrentIndex(index + 1)
        for title, text in zip(self.field_labels, labels):
            title.setText(text)
        self.list.setHorizontalHeaderLabels([labels[0], labels[1], labels[3], "Review"])
        self.verify.setText(actions[0])
        self.complete.setText(actions[1])
        self.record_title.setText(actions[3])
        self.record_hint.setText(TEXT[lang][0])
        self.savebtn.setText(actions[5])
        self.nextbtn.setText(actions[6])
        self.names_btn.setText(labels[0])
        self.times_btn.setText(labels[4])
        self.all_btn.setText(actions[2])
        self.askbtn.setText(actions[7])
        self.question.setPlaceholderText("#2  /  " + labels[0] + "  /  " + labels[4])
        self.refresh_table()
        self.refresh_warning()
        self.update_ready()

    def select_algorithm(self):
        self.ranks.setRowCount(0)
        self.is_cnn = self.algorithm.currentIndex() == 0
        if self.is_cnn:
            stats = cnn_metrics()
            scores = stats["test"]
            correct_val = stats["validation"]["correct"]
            self.lab_status.setText("CNN + Residual CNN   /   3 views")
            self.ranks.setHorizontalHeaderLabels(["Rank", "Candidate", "Model score"])
            self.score_note.setText(
                "The two networks average scores across three views. A top score below 0.50 hides all guesses. Higher scores can still be wrong."
            )
        else:
            stats = json.loads(
                (ROOT.parent / "training/results_comparison/metrics.json").read_text()
            )
            scores = stats["test"]["RBF SVM"]
            correct_val = stats["validation"]["RBF SVM"]["correct"]
            self.lab_status.setText("Baseline   /   78 classes")
            self.ranks.setHorizontalHeaderLabels(["Rank", "Candidate", "Wins out of 77"])
            self.score_note.setText(
                "Each name competes against 77 others. Even 77 wins can be wrong. These votes do not measure certainty."
            )
        self.accuracy.setText(f"{scores['accuracy']:.2%}")
        self.correct.setText(
            f"{scores['correct']} / {scores['total']} correct    ·    Macro F1 {scores['macro_f1']:.3f}"
        )
        self.progress_bar.setValue(round(scores["accuracy"] * 100))
        self.data_note.setText(
            f"Training 2,885 words   /   Validation {correct_val} of 753 correct"
        )
        self.filtered.setVisible(self.is_cnn)
        if self.is_cnn:
            subset = stats["filtered_test"]
            self.filtered.setText(
                f"After filtering   {subset['correct']} / {subset['retained']} correct"
                f"  ({subset['accuracy']:.2%})   ·   Coverage {subset['coverage']:.2%}"
            )
        if self.last_crop is not None:
            self.run_lab()

    def run_lab(self):
        crop = self.last_crop
        self.cropinfo.setText(
            "Selected %d × %d px. Check that only one name is visible." % crop.size
        )
        algorithm = rank_cnn if self.is_cnn else rank_word
        self.work(lambda _: algorithm(crop), self.show_ranking, "Ranking handwritten word")

    def show_ranking(self, ranked):
        if self.is_cnn:
            rule = cnn_metrics().get("validation_filter")
            if rule and ranked[0][1] < rule["threshold"]:
                self.ranks.setRowCount(0)
                self.cropinfo.setText(
                    "Uncertain word. No candidate shown. Inspect the original or select a clearer word."
                )
                return
            rows = [[str(n), name, f"{score:.1%}"] for n, (name, score) in enumerate(ranked, 1)]
        else:
            rows = [
                [str(n), name, f"{round(77*vote)}/77  ({vote:.1%})"]
                for n, (name, vote) in enumerate(ranked, 1)
            ]
        populate(self.ranks, rows)

    def reset_region(self):
        self.region = None
        self.sheet.band.hide()
        self.regionlabel.setText("Whole image")
        self.clear_ocr()

    def clear_ocr(self):
        self.spans = []
        self.showraw.setChecked(False)
        self.showraw.setEnabled(False)
        self.ocrtext.clear()
        self.ocrhint.setText("Unverified text only. This does not change the Review tab.")

    def preview(self, target, image):
        preview = image.copy()
        preview.thumbnail((365, 65))
        pixels = preview.convert("RGB")
        qimg = QImage(
            pixels.tobytes(), pixels.width, pixels.height, pixels.width * 3, QImage.Format_RGB888
        )
        target.setPixmap(QPixmap.fromImage(qimg.copy()))

    # Opening a new page clears the old results.
    def clear_topic(self):
        self.router.reset()
        self.last_context = ""
        self.last_topic = ""
        self.route_info.setText("Ask a question to see the reply time.")

    def page_review(self):
        self.update_ready()
        self.remember()

    def remember(self):
        if self.private_session or (not self.has_report and not self.history.toPlainText()):
            return
        self.record_id = self.archive.put(
            self.record_id,
            self.rows,
            self.checks,
            self.complete.isChecked(),
            self.src if self.has_report else "ASK",
            self.history.toPlainText(),
        )
        if self.archive.problem:
            self.status.setText(self.archive.problem)

    def open_history(self):
        if not self.busy():
            HistoryDialog(self, self.archive, CODES[self.language.currentIndex()]).exec_()
            if not self.archive.enabled:
                self.private_session = True
                self.status.setText("History paused. Enable it before starting a new search.")
            elif self.private_session:
                self.status.setText("History will resume with the next new search.")

    def new_search(self):
        if self.busy():
            return
        self.clear()
        self.status.setText("New search. Choose a photo to begin.")
        if self.browse():
            self.live()

    def browse(self):
        if self.busy():
            return
        name, _ = QFileDialog.getOpenFileName(
            self,
            "Open a de-identified page",
            "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)",
        )
        if name:
            return self.load(Path(name))
        return False

    def load(self, path):
        try:
            image = get_image(path)
        except Exception as e:
            self.fail(str(e))
            return False
        self.clear()
        self.current = path
        self.image = image
        self.filename.setText(path.name[:38] + "    /    %d × %d px" % image.size)
        self.boost.setEnabled(True)
        self.redraw()
        self.go.setEnabled(True)
        self.ocrbtn.setEnabled(True)
        self.handbtn.setEnabled(True)
        self.status.setText(
            "Local image loaded. Use a de-identified page. Select Analyze with Qwen for live extraction."
        )
        return True

    def redraw(self):
        if self.image is None:
            return
        image = self.image
        if self.boost.isChecked():
            start = time.perf_counter_ns()
            if self.enhanced is None:
                self.enhanced = enhance(image, 1536)
                message = "Enhanced"
            else:
                message = "Reused preview"
            image = self.enhanced.convert("RGB")
            self.image_info.show()
            self.image_info.setText(
                f"{message}   /   {(time.perf_counter_ns()-start)/1e6:.2f} ms to prepare"
            )
        self.sheet.band.hide()
        self.pic = QPixmap.fromImage(
            QImage(
                image.tobytes(), image.width, image.height, image.width * 3, QImage.Format_RGB888
            ).copy()
        )
        self.fit()

    def practice(self):
        if self.busy():
            return
        if self.load(ROOT / "demo" / "practice.png"):
            self.results(practice_data(), "PRACTICE   /   PRE-FILLED")
            self.status.setText(
                "Practice uses pre-filled fictional data. Click Analyze with Qwen to run your own model on this page."
            )

    def clear(self):
        if self.busy():
            return
        self.pic = None
        self.image = None
        self.enhanced = None
        self.image_times = {}
        self.image_info.hide()
        self.image_info.setToolTip("")
        self.image_info.clear()
        self.boost.setChecked(False)
        self.boost.setEnabled(False)
        self.current = None
        self.sheet.clear()
        self.sheet.resize(1, 1)
        self.sheet.band.hide()
        self.zoom = 1
        self.filename.setText("No page selected")
        self.reset_region()
        self.last_crop = None
        self.wordpreview.setText("Select a single word on the left.")
        self.question.clear()
        self.ranks.setRowCount(0)
        self.cropinfo.setText("No word selected.")
        self.reset_rows()
        self.go.setEnabled(False)
        self.ocrbtn.setEnabled(False)
        self.handbtn.setEnabled(False)
        self.status.setText("Cleared. Open an image or choose Practice.")

    def reset_rows(self):
        self.results({"rows": [], "lines": []}, "AWAITING ANALYSIS")

    def changezoom(self, by):
        self.zoom = min(5, max(1, self.zoom + by)) if by else 1
        self.fit()

    def fit(self):
        if self.pic is None:
            return
        s = self.viewport.viewport().size()
        f = (
            min(
                max(50, s.width() - 14) / self.pic.width(),
                max(50, s.height() - 14) / self.pic.height(),
            )
            * self.zoom
        )
        show = self.pic.scaledToWidth(
            max(1, round(self.pic.width() * f)), Qt.SmoothTransformation
        )
        self.sheet.band.hide()
        self.sheet.setPixmap(show)
        self.sheet.resize(show.size())
        self.z.setText(f"{f:.0%}")

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self.fit)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self.fit)

    def results(self, data, source):
        self.record_id = None
        self.private_session = not self.archive.enabled
        self.clear_topic()
        self.condition.clear()
        self.has_report = bool(data["rows"]) or data.get("kind") in (
            "unreadable",
            "other",
            "prescription",
        )
        self.src = source
        self.raw = data["lines"]
        self.other_view = data.get("comparison")
        if source.startswith("QWEN"):
            self.reset_region()
        if self.other_view is not None:
            self.ocrhint.setText(
                "Conflicting or uncertain text withheld. Inspect Review → Read transcript or select one line."
            )
            self.ocrtext.clear()
        elif self.raw and source.startswith("QWEN"):
            self.reset_region()
            self.ocrhint.setText(
                "Qwen medication lines from Analyze. Unverified. Drag over a line to read it separately."
            )
            self.ocrtext.setPlainText("\n".join(self.raw))
        self.rows = [dict(r) for r in data["rows"]]
        self.originals = [dict(r) for r in self.rows]
        self.checks = [False] * len(self.rows)
        self.complete.setChecked(False)
        self.history.clear()
        self.tabs.setCurrentIndex(0)
        self.mode.setText(source)
        self.index = -1
        populate(self.list, [[""] * 4 for row in self.rows])
        self.refresh_table()
        if self.rows:
            self.list.selectRow(0)
            self.select(0)
        else:
            self.select(-1)
        self.update_ready()
        if self.has_report and not source.startswith("PRACTICE"):
            self.remember()

    def refresh_table(self):
        lang = CODES[self.language.currentIndex()]
        for edit in self.edits:
            edit.setPlaceholderText(PENDING[lang])
            edit.setToolTip(pending_text(lang) if not edit.text() else edit.text())
        for i, r in enumerate(self.rows):
            status = TEXT[lang][3] if self.checks[i] else TEXT[lang][2]
            if r.get("blocked") or r.get("unclear"):
                status = TEXT[lang][5]
            for j, value in enumerate((r["name"], r["strength"], r["frequency"], status)):
                item = self.list.item(i, j)
                unavailable = not value or (j < 3 and missing(value))
                item.setText(PENDING[lang] if unavailable else value)
                item.setToolTip(pending_text(lang) if unavailable else value)

    def select(self, i):
        self.index = i
        r = self.rows[i] if 0 <= i < len(self.rows) else {}
        self.heading.setText(
            "Medication fields" if not r else f"Medication {i+1} of {len(self.rows)}"
        )
        self.evidence.setText(
            "Source text   /   " + (r.get("evidence") or "No matching line")
            if r
            else (
                REPORT[CODES[self.language.currentIndex()]][3]
                if self.has_report
                else "Select a prescription image and run the model."
            )
        )
        for k, edit in zip(FIELDS, self.edits):
            edit.setText(r.get(k, ""))
            edit.setEnabled(bool(r))
            edit.setCursorPosition(0)
            edit.setToolTip(edit.text() or pending_text(CODES[self.language.currentIndex()]))
        self.nextbtn.setEnabled(len(self.rows) > 1)
        self.verify.setChecked(self.checks[i] if r else False)
        self.textbtn.setEnabled(bool(self.raw or self.other_view))
        self.refresh_warning()

    def refresh_warning(self):
        r = self.rows[self.index] if self.index >= 0 else {}
        lang = CODES[self.language.currentIndex()]
        absent = [title for k, title in zip(FIELDS, LABELS[lang]) if missing(r.get(k, ""))]
        self.verify.setEnabled(bool(r))
        text = "Compare every field with the image. Only a pharmacist or prescriber can confirm the prescription."
        if absent and r:
            text = (
                "Unclear or absent — "
                + ", ".join(absent)
                + ". Leave gaps blank. You can still mark this row as reviewed."
            )
        elif r and (r["unclear"] or r["flags"]):
            text = "Uncertain transcription. A review tick does not resolve ambiguous text."
        if r and any(r[k] != self.originals[self.index][k] for k in FIELDS):
            text = "Manually edited. " + text
        if lang != "en":
            words = TEXT[lang]
            text = (words[9] + " — " + ", ".join(absent) + ". " if absent else "") + words[0]
            if r.get("edited"):
                text = words[11] + " · " + text
        if r.get("page_conflict") or r.get("blocked"):
            text = ACTIONS[lang][4] + "  ·  Read transcript"
        if not r and self.has_report:
            text = pending_text(lang)
        self.warning.setText(text)

    # An edit cancels the previous review to avoid exporting stale data.
    def changed(self, *args):
        i = self.index
        if i < 0:
            return
        for k, w in zip(FIELDS, self.edits):
            self.rows[i][k] = w.text().strip()
        if self.history.toPlainText() and not self.history.toPlainText().strip().endswith(
            "Check the updated draft."
        ):
            self.history.appendPlainText(
                "Fields edited. Earlier replies may be outdated. Check the updated draft."
            )
        self.clear_topic()
        self.rows[i]["edited"] = any(self.rows[i][k] != self.originals[i][k] for k in FIELDS)
        self.verify.setChecked(False)
        self.confirm(False)
        self.refresh_warning()

    def confirm(self, state):
        i = self.index
        if i < 0:
            return
        self.clear_topic()
        self.checks[i] = bool(state)
        if not state:
            self.complete.setChecked(False)
        self.refresh_table()
        self.update_ready()
        self.remember()

    def next_row(self):
        self.list.selectRow((self.index + 1) % len(self.rows))

    def update_ready(self):
        has_rows = bool(self.rows)
        self.count.setText(f"{sum(self.checks)} / {len(self.rows)} reviewed")
        self.timelinebtn.setEnabled(self.has_report)
        self.complete.setEnabled(has_rows)
        self.savebtn.setEnabled(self.has_report)
        lang = CODES[self.language.currentIndex()]
        if not self.has_report:
            self.summary.setPlainText("Open an image and select Analyze with Qwen.")
            self.export_status.setText("No report yet.")
            return
        if has_rows:
            text = describe(self.rows, self.checks, list(range(len(self.rows))), "all", lang)
        else:
            text = REPORT[lang][3] + "\n" + pending_text(lang)
            self.evidence.setText(REPORT[lang][3])
        self.summary.setPlainText(self.src + "\n" + text)
        gaps = [str(i + 1) for i, r in enumerate(self.rows) if any(missing(r[k]) for k in FIELDS)]
        msg = "PDF  ·  " + REPORT[lang][0]
        if gaps:
            msg += "  ·  " + PENDING[lang] + "  #" + ", #".join(gaps)
        self.export_status.setText(msg)

    def transcript(self):
        box = QDialog(self)
        box.setWindowTitle("Read transcript  /  Unverified drafts")
        box.resize(740, 490)
        layout = QVBoxLayout(box)
        lang = CODES[self.language.currentIndex()]
        layout.addWidget(label(TEXT[lang][0], "warn", True))
        if self.other_view is not None:
            layout.addWidget(label(ACTIONS[lang][4], "warn", True))
        for title, lines in [("Original view", self.raw), ("Enhanced view", self.other_view)]:
            if lines is not None:
                layout.addWidget(label(title, "tag"))
                area = note()
                area.setPlainText("\n".join(lines) or "[?]")
                layout.addWidget(area)
        layout.addWidget(button("Close", box.accept))
        box.exec_()

    def ask(self, q=None):
        question = q or self.question.text().strip()
        if not question or self.busy():
            return
        start = time.perf_counter_ns()
        lang = (["auto"] + CODES)[self.lang.currentIndex()]
        if lang == "auto" and q:
            lang = CODES[self.language.currentIndex()]
        self.question.clear()
        self.history.appendPlainText("› " + question)
        previous = self.last_context if question == self.last_topic else self.last_topic
        plan = self.router.plan(
            question, self.rows, self.checks, lang, self.condition.text().strip(), previous
        )

        def show_reply(reply):
            self.history.appendPlainText(reply + "\n")
            elapsed = (time.perf_counter_ns() - start) / 1e6
            self.last_reply_ms = elapsed
            duration = f"{elapsed:.2f} ms"
            self.route_info.setText(
                f"{plan.label}   ·   {duration} to reply   ·   {plan.planning_us:.0f} µs to plan"
            )
            self.route_info.setToolTip(
                "Planned path   "
                + " → ".join(plan.path)
                + "\nReply time ends at text insertion. History storage and repaint are excluded."
            )
            self.last_topic = question if plan.category == "health" else ""
            self.last_context = plan.previous
            self.remember()

        if plan.method == "model":
            self.route_info.setText("Checking the question locally…")
            # Publish changes to the reply cache only when the job finishes on time.
            router = deepcopy(self.router)
            rows, checks = deepcopy(self.rows), self.checks.copy()

            def accept(reply):
                self.router = router
                show_reply(reply)

            self.work(
                lambda _: router.execute(plan, rows, checks),
                accept,
                "Checking the question with local Qwen",
                show_reply,
            )

        else:
            show_reply(self.router.execute(plan, self.rows, self.checks))

    def save(self):
        if not self.has_report:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save research PDF", "Sehat-Guru-draft.pdf", "PDF files (*.pdf)"
        )
        if path:
            try:
                if not path.lower().endswith(".pdf"):
                    path += ".pdf"
                export_pdf(
                    path,
                    self.rows,
                    self.checks,
                    self.src,
                    CODES[self.language.currentIndex()],
                    self.complete.isChecked(),
                )
                if not Path(path).is_file() or Path(path).stat().st_size < 500:
                    raise OSError("Unable to save PDF. Choose another location.")
                self.status.setText("PDF saved locally. Treat the exported file as sensitive.")
            except Exception as e:
                self.fail(str(e))

    def crop(self, rect):
        if not self.pic or self.busy():
            return
        w, h = self.image.size
        crop = self.image.crop(tuple(round(v * n) for v, n in zip(rect, (w, h, w, h))))
        if min(crop.size) < 2:
            return
        if self.tabs.currentIndex() == 4:
            self.region = crop
            self.preview(self.regionlabel, crop)
            self.clear_ocr()
            self.ocrhint.setText(
                "Selected region. Click Qwen handwriting or Run Tesseract. Use Whole image to reset."
            )
            return
        self.tabs.setCurrentIndex(3)
        self.ranks.setRowCount(0)
        self.last_crop = None
        self.preview(self.wordpreview, crop)
        if crop.width < 1.3 * crop.height or (crop.height > 0.38 * h and h > 0.65 * w):
            self.cropinfo.setText(
                "This box may contain several lines. Draw a wider, shorter box around one name only."
            )
            return
        self.last_crop = crop
        self.run_lab()

    def busy(self):
        return self.job is not None

    def poll_job(self):
        job = self.job
        if job is None:
            return
        now = time.monotonic()
        if now >= job.end:
            self.timed_out()
            return
        while not job.messages.empty():
            event, value = job.messages.get()
            if event == "progress":
                self.stage = value
            elif event == "timeout":
                self.timed_out()
                return
            elif event == "error":
                self.unlock()
                if self.network.text().endswith("checking"):
                    self.network.setText("Ollama   /   unavailable")
                self.fail(value)
                return
            else:
                self.unlock()
                self.status.setText(
                    f"Completed locally in {(now-self.start)*1000:.1f} ms. Check results against the original."
                )
                self.on_success(value)
                return
        self.status.setText(f"{self.stage}     /     {now-self.start:.0f} s of {LIMIT} s")

    def fail(self, message):
        self.status.setText("Attention   /   " + message[:240])
        QMessageBox.warning(self, "Sehat Guru", message[:380])

    def work(self, fn, done, stage, on_timeout=None):
        if self.busy():
            return
        self.start = time.monotonic()
        self.stage = stage
        self.status.setText(stage)
        self.on_success = done
        self.on_timeout = on_timeout
        self.set_controls(False)
        self.job = Job(fn, self.start + LIMIT)
        self.timer.start(20)

    def set_controls(self, enabled):
        for widget in (self.split, self.probe, self.newbtn, self.pastbtn):
            widget.setEnabled(enabled)

    def unlock(self):
        self.timer.stop()
        self.job = None
        self.set_controls(True)

    def timed_out(self):
        self.unlock()
        if self.network.text().endswith("checking"):
            self.network.setText("Ollama   /   unavailable")
        message = "Pending · Time limit reached. No incomplete result was accepted."
        if self.on_timeout:
            self.on_timeout(message)
        self.status.setText(f"{message}   /   {(time.monotonic()-self.start)*1000:.0f} ms")

    def test_model(self):
        self.network.setText("Local model   /   checking")
        self.work(lambda _: check(), self.model_found, "Checking Ollama")

    def model_found(self, value):
        self.network.setText(value)

    # Discard practice answers before sending the image to Ollama.
    def live(self):
        if self.busy() or self.image is None:
            return
        self.reset_rows()
        self.reset_region()
        self.image_info.hide()
        image, preview = self.image, self.enhanced
        times = {}
        self.image_times = times

        def read(notify):
            return analyze(image, notify, prepared=preview, timings=times, fast=True)

        self.work(read, self.live_done, "Starting local model", self.pending_page)

    def pending_page(self, message):
        self.image_times = {}
        self.results({"kind": "unreadable", "rows": [], "lines": []}, "PENDING   /   TIME LIMIT")
        self.image_info.setToolTip("")
        self.image_info.setText(message + " Try a clearer photo or select one line in OCR.")
        self.image_info.show()

    def live_done(self, data):
        times = self.image_times
        if times:
            stages = []
            if "enhance_ms" in times:
                stages.append(f"Enhance {times['enhance_ms']:.1f} ms")
            if times.get("preview_reused"):
                stages.append("Reused preview")
            stages.append(f"Analysis {times['total_ms']:.1f} ms")
            self.image_info.setText("   /   ".join(stages))
            self.image_info.setToolTip(
                "Overlapping times cannot be added.\n" + json.dumps(times, indent=2)
            )
            self.image_info.show()
        if data["kind"] == "prescription":
            self.network.setText("Local vision ready  ·  qwen3.5:4b")
        if data["kind"] != "prescription":
            self.results(data, "NO ROWS   /   " + data["kind"].upper())
            self.status.setText(
                "This page was classified as unreadable or unrelated. No medicine fields accepted."
            )
        else:
            self.results(data, "QWEN 3.5   /   2 VIEWS")
        if self.archive.problem:
            self.status.setText(self.archive.problem)
        elif self.record_id and self.archive.enabled:
            self.status.setText(
                self.status.text()
                + "   ·   History"
                + (" (session only)" if not self.archive.path else " (Windows account)")
            )

    def ocr(self):
        lang = (PACKS + ["auto"])[self.ocr_lang.currentIndex()]
        image = self.region if self.region is not None else self.image
        self.clear_ocr()

        def show(spans):
            self.spans = spans
            self.showraw.setEnabled(bool(spans))
            self.render_ocr()

        self.work(
            lambda _: read_ocr(image, lang)[0],
            show,
            "Comparing printed OCR passes",
            self.ocrtext.setPlainText,
        )

    def render_ocr(self):
        self.ocrhint.setText(
            "Tesseract • "
            + ("Selected region" if self.region is not None else "Whole page")
            + " • Unverified"
        )
        self.ocrtext.setPlainText(display_ocr(self.spans, self.showraw.isChecked()))

    def handwrite(self):
        image = self.region if self.region is not None else self.image
        self.clear_ocr()

        def show(text):
            self.ocrhint.setText(
                "Qwen • "
                + ("Selected region" if self.region is not None else "Whole page")
                + " • Unverified. [?] marks unclear text."
            )
            self.ocrtext.setPlainText(text)

        self.work(
            lambda _: handwriting(image),
            show,
            "Reading handwriting with local Qwen",
            self.ocrtext.setPlainText,
        )

    def closeEvent(self, e):
        if self.busy():
            e.ignore()
            self.status.setText("Wait for the current local request to finish before closing.")
        else:
            super().closeEvent(e)
