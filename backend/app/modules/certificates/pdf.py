"""Student certificate PDF (A4, reportlab): bonafide, transfer and leaving.

Text uses the fonts and drawing helpers of the fee receipt, so Devanagari names render the same
way on every document. English wording; nothing school-specific is written here (the school and
branch names, logo and every value come from the certificate's snapshot).
"""

import io
from datetime import date
from typing import Any

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen.canvas import Canvas

from app.modules.fees.receipt import _draw_logo, _fmt_date, _font_name, _text

TITLES = {
    "bonafide": "BONAFIDE CERTIFICATE",
    "transfer": "TRANSFER CERTIFICATE",
    "leaving": "LEAVING CERTIFICATE",
}
MAX_BODY_LINES = 8
MAX_TABLE_ROWS = 20


def _wrap(text: str, size: float, width: float, bold: bool = False) -> list[str]:
    """Word-wrap `text` to `width` points in the font used for it."""
    font = _font_name(text, bold)
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if not current or pdfmetrics.stringWidth(candidate, font, size) <= width:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current or not lines:
        lines.append(current)
    return lines


def _iso(value: Any) -> str:
    """A date stored as an ISO string in the snapshot, shown as dd-mm-yyyy ('-' when empty)."""
    if not value:
        return "-"
    return _fmt_date(date.fromisoformat(str(value)))


def _value(value: Any) -> str:
    text = str(value).strip() if value not in (None, "") else ""
    return text or "-"


def _table_rows(d: dict[str, Any]) -> list[tuple[str, str]]:
    snap = d["data"]
    guardians = snap.get("guardians") or {}
    rows: list[tuple[str, str]] = [
        ("Student's name", _value(snap.get("student_name"))),
        ("Admission no.", _value(snap.get("admission_no"))),
        ("Gender", _value(str(snap.get("gender") or "").capitalize())),
        ("Date of birth", _iso(snap.get("date_of_birth"))),
        ("Father's name", _value(guardians.get("father"))),
        ("Mother's name", _value(guardians.get("mother"))),
        ("Guardian's name", _value(guardians.get("guardian"))),
        ("Class", _value(snap.get("class_label"))),
        ("Academic year", _value(snap.get("academic_year"))),
        ("Date of admission", _iso(snap.get("admission_date"))),
        ("Previous school", _value(snap.get("previous_school"))),
    ]
    if d["type"] == "bonafide":
        rows.append(("Purpose", _value(snap.get("purpose"))))
        return rows
    rows += [
        ("Date of leaving", _iso(snap.get("leaving_date"))),
        ("Reason for leaving", _value(snap.get("reason"))),
        ("Conduct", _value(snap.get("conduct"))),
        ("Remarks", _value(snap.get("remarks"))),
    ]
    if snap.get("pen"):
        rows.append(("PEN", _value(snap.get("pen"))))
    return rows


def _draw_cancelled_mark(c: Canvas, width: float, height: float) -> None:
    c.saveState()
    c.translate(width / 2, height / 2)
    c.rotate(35)
    c.setFillColorRGB(0.8, 0.1, 0.1)
    c.setFillAlpha(0.18)
    c.setFont(_font_name("CANCELLED", True), 80)
    c.drawCentredString(0, 0, "CANCELLED")
    c.restoreState()


def build_certificate_pdf(d: dict[str, Any]) -> bytes:
    """`d`: type, serial_no, issued_on (date), logo_png, duplicate, cancelled, cancelled_on (date
    or None) and `data` (the snapshot taken at issue)."""
    buf = io.BytesIO()
    width, height = A4
    c = Canvas(buf, pagesize=A4)
    snap = d["data"]
    title = TITLES.get(str(d["type"]), "CERTIFICATE")
    c.setTitle(f"{title} {d['serial_no']}")
    margin = 18 * mm
    right = width - margin
    content_width = right - margin

    c.setLineWidth(1)
    c.rect(margin / 2, margin / 2, width - margin, height - margin)
    if d["cancelled"]:
        _draw_cancelled_mark(c, width, height)

    _draw_logo(c, d.get("logo_png"), margin, height - margin - 2 * mm)
    if d["duplicate"]:
        c.setFillColorRGB(0.1, 0.1, 0.1)
        _text(c, right, height - margin - 2 * mm, "Duplicate copy", 10, bold=True, align="right")

    y = height - margin - 8 * mm
    _text(c, width / 2, y, _value(snap.get("school_name"))[:80], 16, bold=True, align="center")
    y -= 6 * mm
    _text(c, width / 2, y, _value(snap.get("branch_name"))[:80], 11, align="center")
    y -= 9 * mm
    _text(c, width / 2, y, title, 13, bold=True, align="center")
    y -= 5 * mm
    c.line(margin, y, right, y)
    y -= 8 * mm

    _text(c, margin, y, f"Serial no: {d['serial_no']}", 10)
    _text(c, right, y, f"Date: {_fmt_date(d['issued_on'])}", 10, align="right")
    y -= 10 * mm

    if d["type"] == "bonafide":
        body = (
            f"This is to certify that {_value(snap.get('student_name'))}, admission number "
            f"{_value(snap.get('admission_no'))}, is a student of this school"
        )
        if snap.get("class_label"):
            body += f", studying in {snap['class_label']}"
        if snap.get("academic_year"):
            body += f", academic year {snap['academic_year']}"
        body += "."
        for line in _wrap(body, 11, content_width)[:MAX_BODY_LINES]:
            _text(c, margin, y, line, 11)
            y -= 6 * mm
        y -= 4 * mm

    rows = _table_rows(d)[:MAX_TABLE_ROWS]
    label_x = margin
    value_x = margin + 52 * mm
    value_width = right - value_x
    for label, value in rows:
        lines = _wrap(value, 10, value_width)[:3]
        _text(c, label_x, y, label, 10)
        for i, line in enumerate(lines):
            _text(c, value_x, y - i * 4.8 * mm, line, 10, bold=True)
        y -= max(6.5 * mm, len(lines) * 4.8 * mm + 1.5 * mm)

    if d["cancelled"]:
        y -= 4 * mm
        when = _fmt_date(d["cancelled_on"]) if d.get("cancelled_on") else "-"
        _text(c, margin, y, f"Cancelled on {when}", 10, bold=True)
        y -= 6 * mm
        for line in _wrap(f"Reason: {_value(d.get('cancel_reason'))}", 10, content_width)[:2]:
            _text(c, margin, y, line, 10)
            y -= 5 * mm

    sig_y = margin + 28 * mm
    slot = content_width / 3
    for i, label in enumerate(("Class teacher", "Clerk", "Headmaster")):
        x0 = margin + i * slot
        c.line(x0, sig_y, x0 + slot - 8 * mm, sig_y)
        _text(c, x0, sig_y - 5 * mm, label, 10)

    c.showPage()
    c.save()
    return buf.getvalue()
