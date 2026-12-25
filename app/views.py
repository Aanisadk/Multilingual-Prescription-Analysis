"""Build the five tabs. Button actions live in window.py."""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QGridLayout, QLineEdit, QCheckBox, QComboBox, QProgressBar
from widgets import label, button, row, note, table
from engine import FIELDS, HEADERS
from paths import METHODS
from languages import LANGS
from readback import TEXT


def review_tab(window):
    layout = window.page("Review")
    window.mode = label("", "tag")
    window.count = label("", "caption")
    layout.addLayout(row(window.mode, None, window.count))
    window.heading = label("Medication fields", "title")
    layout.addWidget(window.heading)
    window.list = table(["Medicine", "Strength", "Frequency", "Review"])
    window.list.verticalHeader().show()
    window.list.setMinimumHeight(115)
    window.list.setMaximumHeight(128)
    window.list.currentCellChanged.connect(lambda i, *_: window.select(i))
    layout.addWidget(window.list, 1)
    window.evidence = label("", "caption", True)
    window.evidence.setTextInteractionFlags(Qt.TextSelectableByMouse)
    layout.addWidget(window.evidence)
    grid = QGridLayout()
    grid.setHorizontalSpacing(12)
    grid.setVerticalSpacing(5)
    window.edits = []
    window.field_labels = []
    for i, (k, name) in enumerate(zip(FIELDS, HEADERS)):
        r, c = 2 * (i // 3), i % 3
        window.field_labels.append(label(name, "caption"))
        grid.addWidget(window.field_labels[-1], r, c)
        line = QLineEdit()
        line.setMaxLength(140)
        line.setPlaceholderText("Check original")
        line.textEdited.connect(window.changed)
        grid.addWidget(line, r + 1, c)
        window.edits.append(line)
    layout.addLayout(grid)
    window.warning = label("", "warn", True)
    layout.addWidget(window.warning)
    window.verify = QCheckBox("I reviewed this row, including any gaps.")
    window.verify.clicked.connect(window.confirm)
    window.nextbtn = button("Next row", window.next_row)
    layout.addLayout(row(window.verify, None, window.nextbtn))
    window.timelinebtn = button(
        "View timing record", lambda: window.tabs.setCurrentIndex(1), "main"
    )
    window.textbtn = button("Read transcript", window.transcript)
    layout.addLayout(row(window.textbtn, None, window.timelinebtn))
    layout.addStretch()


def timing_tab(window):
    layout = window.page("Timing")
    window.record_title = label("Timing record", "title")
    window.record_hint = label(TEXT["en"][0], "warn", True)
    layout.addWidget(window.record_title)
    layout.addWidget(window.record_hint)
    window.summary = note()
    window.summary.setMinimumHeight(230)
    layout.addWidget(window.summary, 1)
    window.complete = QCheckBox("I compared the list of medicines with the full page.")
    window.complete.clicked.connect(window.page_review)
    window.export_status = label("", "caption", True)
    layout.addWidget(window.export_status)
    layout.addWidget(window.complete)
    window.savebtn = button("Export PDF", window.save, "main")
    window.language = QComboBox()
    window.language.addItems(list(LANGS))
    window.language.currentIndexChanged.connect(window.switch_language)
    layout.addLayout(
        row(
            button("Back to review", lambda: window.tabs.setCurrentIndex(0)),
            None,
            window.language,
            window.savebtn,
        )
    )


def questions_tab(window):
    layout = window.page("Ask")
    layout.setSpacing(6)
    layout.addWidget(label("Ask about your prescription or health", "title"))
    layout.addWidget(
        label(
            "Ask about a row, a condition, symptoms, medicine uses or Ayurveda. General answers may be wrong. Confirm with a clinician. For emergencies in India call 112.",
            "caption",
            True,
        )
    )
    window.lang = QComboBox()
    window.lang.addItems(["Auto language"] + list(LANGS))
    window.names_btn = button("Names", lambda: window.ask("Medicine names"))
    window.times_btn = button("Timing", lambda: window.ask("Timing"))
    window.all_btn = button("All fields", lambda: window.ask("All fields"))
    layout.addLayout(row(window.lang, window.names_btn, window.times_btn, window.all_btn, None))
    window.condition = QLineEdit()
    window.condition.setMaxLength(100)
    window.condition.setPlaceholderText("Optional condition as written by the clinician")
    window.condition.textEdited.connect(window.clear_topic)
    layout.addWidget(window.condition)
    layout.addLayout(
        row(
            button("Fever", lambda: window.ask("What is fever?")),
            button("Azithromycin", lambda: window.ask("What is Azithromycin used for?")),
            button("Ayurveda", lambda: window.ask("Is Ayurveda safe?")),
            None,
        )
    )
    window.history = note()
    window.history.setPlaceholderText(
        "What are common symptoms of asthma?\n২ নম্বর ওষুধটি কতবার লেখা আছে?\n\nHistory saves recent questions locally when enabled."
    )
    window.history.setMinimumHeight(115)
    layout.addWidget(window.history, 1)
    window.route_info = label("Ask a question to see the reply time.", "tag", True)
    window.route_info.setToolTip(
        "Elapsed time until the full answer is inserted, including routing and model waits. Excludes repaint and history storage."
    )
    window.path_menu = QComboBox()
    window.path_menu.setMaximumWidth(164)
    window.path_menu.addItems(list(METHODS))
    window.path_menu.setToolTip(
        "Select a path algorithm. Each change starts with an empty reply cache."
    )
    window.path_menu.currentTextChanged.connect(window.set_path_method)
    layout.addLayout(row(window.path_menu, window.route_info))
    window.question = QLineEdit()
    window.question.setMaxLength(350)
    window.question.setPlaceholderText("How often for #2?  /  ২ নম্বরটি কতবার?")
    window.question.returnPressed.connect(window.ask)
    window.askbtn = button("Ask", window.ask, "main")
    layout.addLayout(row(window.question, window.askbtn))


def lab_tab(window):
    layout = window.page("ML lab")
    layout.addWidget(label("Handwritten word classifier", "title"))
    layout.addWidget(
        label(
            "Drag around one handwritten name in Latin script. Only 78 names are known. Unfamiliar words can receive high scores.",
            "caption",
            True,
        )
    )
    window.algorithm = QComboBox()
    window.algorithm.addItems(["Ensemble A+B", "HOG + SVM"])
    window.lab_status = label("", "tag", True)
    layout.addLayout(row(window.algorithm, window.lab_status))
    window.last_crop = None
    window.wordpreview = label("Select a single word on the left.", "caption")
    window.wordpreview.setAlignment(Qt.AlignCenter)
    window.wordpreview.setFixedHeight(70)
    window.wordpreview.setStyleSheet("background:#eef4f4;border-radius:6px;")
    layout.addWidget(window.wordpreview)
    window.cropinfo = label("Exclude the dose, numbers and nearby words.", "warn", True)
    layout.addWidget(window.cropinfo)
    window.ranks = table(["Rank", "Candidate", "Wins out of 77"])
    window.ranks.setFixedHeight(158)
    layout.addWidget(window.ranks)
    window.score_note = label("", "caption", True)
    layout.addWidget(window.score_note)
    layout.addWidget(label("ALL TEST WORDS   /   TOP-1 ACCURACY", "tag"))
    window.accuracy = label("", "stat")
    window.correct = label("", "caption", True)
    layout.addLayout(row(window.accuracy, window.correct))
    window.progress_bar = QProgressBar()
    window.progress_bar.setTextVisible(False)
    window.progress_bar.setFixedHeight(8)
    layout.addWidget(window.progress_bar)
    window.data_note = label("", "caption", True)
    layout.addWidget(window.data_note)
    window.filtered = label("", "caption", True)
    layout.addWidget(window.filtered)
    layout.addWidget(
        label(
            "Single word crops only. Qwen reads whole pages independently. Always verify against the original.",
            "warn",
            True,
        )
    )
    layout.addStretch()
    window.algorithm.currentIndexChanged.connect(window.select_algorithm)
    window.select_algorithm()


def ocr_tab(window):
    layout = window.page("OCR")
    layout.addWidget(label("Read text from the image", "title"))
    layout.addWidget(
        label(
            "For handwriting, drag around one line on the left while this tab is open. Choose Qwen handwriting. For print, try Tesseract.",
            "caption",
            True,
        )
    )
    window.region = None
    window.regionlabel = label("Whole image", "tag", True)
    window.regionlabel.setAlignment(Qt.AlignCenter)
    window.regionlabel.setFixedHeight(65)
    layout.addWidget(window.regionlabel)
    window.handbtn = button("Qwen handwriting", window.handwrite, "main")
    window.ocrbtn = button("Run Tesseract", window.ocr)
    window.ocr_lang = QComboBox()
    window.ocr_lang.addItems(list(LANGS) + ["EN + BN + HI"])
    layout.addLayout(row(window.handbtn, button("Whole image", window.reset_region), None))
    layout.addLayout(row(window.ocr_lang, window.ocrbtn, None))
    window.showraw = QCheckBox("Show unfiltered Tesseract guesses")
    window.showraw.clicked.connect(window.render_ocr)
    window.showraw.setEnabled(False)
    layout.addWidget(window.showraw)
    window.ocrhint = label(
        "Readings here are unverified and never replace Review fields.", "warn", True
    )
    layout.addWidget(window.ocrhint)
    window.ocrtext = note()
    window.ocrtext.setMinimumHeight(132)
    layout.addWidget(window.ocrtext, 1)
