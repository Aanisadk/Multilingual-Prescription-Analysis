"""Export what was read, including omissions. No machine guesses in missing cells."""

from html import escape
from PyQt5.QtGui import QTextDocument, QFont, QPageSize, QPageLayout, QPdfWriter
from PyQt5.QtCore import QMarginsF, QSaveFile, QIODevice
from engine import FIELDS, missing
from readback import LABELS, TEXT
from languages import ACTIONS, FONTS, REPORT, display_value, pending_text


def report_html(rows, checks, source, lang, page_checked=False):
    if len(rows) != len(checks):
        raise ValueError("Review status does not match the rows.")
    words = TEXT[lang]
    title, _, page, no_rows = REPORT[lang]
    direction = "rtl" if lang == "ur" else "ltr"
    notice = '<p style="color:#994212"><b>'
    page_state = words[3] if page_checked else words[2]
    parts = [
        f'<div dir="{direction}"><h1 style="color:#006c60">Sehat Guru &nbsp; / &nbsp; {title}</h1>',
        '<p dir="ltr">' + escape(source) + "</p>",
        notice + words[0] + "</b></p>",
        f"<p>{page} · {page_state}</p>",
    ]
    if not rows:
        parts.append(notice + no_rows + "</b></p>")
    if any(r.get("page_conflict") for r in rows):
        parts.append(notice + ACTIONS[lang][4] + "</b></p>")
    for i, r in enumerate(rows):
        states = [words[3] if checks[i] else words[2]]
        if any(missing(r[k]) for k in FIELDS):
            states.append(words[4])
        if r.get("unclear") or r.get("blocked"):
            states.append(words[5])
        if r.get("edited"):
            states.append(words[11])
        parts.append(f'<h3 style="color:#006c60">#{i+1} &nbsp; ' + " · ".join(states) + "</h3>")
        parts.append('<table width="100%" cellspacing="2" cellpadding="5">')
        for k, label in zip(FIELDS, LABELS[lang]):
            absent = missing(r[k])
            value = pending_text(lang) if absent else display_value(r[k], lang)
            bg = "#fff0d5" if absent else "#f1f4f6"
            parts.append(
                f'<tr><td bgcolor="#e7f5ef" width="35%">{label}</td>'
                f'<td bgcolor="{bg}">{escape(value)}</td></tr>'
            )
        parts.append(
            f'<tr><td colspan="2" style="color:#934315">{title} · {words[0]}</td></tr></table>'
        )
    return "".join(parts) + "</div>"


def export_pdf(path, rows, checks, source, lang, page_checked=False):
    html = report_html(rows, checks, source, lang, page_checked)
    output = QSaveFile(str(path))
    if not output.open(QIODevice.WriteOnly):
        raise OSError(output.errorString())
    writer = QPdfWriter(output)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setResolution(96)
    writer.setPageMargins(QMarginsF(15, 14, 15, 14), QPageLayout.Millimeter)
    writer.setTitle("Sehat Guru | Unverified draft")
    doc = QTextDocument()
    doc.setDefaultFont(QFont(FONTS[lang], 11))
    doc.setHtml(html)
    doc.print_(writer)
    del writer
    if output.size() < 500 or not output.commit():
        raise OSError("Unable to save the PDF. Choose another location.")
