"""One-page payslip PDF (reportlab), in the same look as the fee receipt.

Text uses the fonts and drawing helpers of the fee receipt module, so Devanagari names and the
rupee sign render the same way on both documents.
"""

import calendar
import io
from typing import Any

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

from app.modules.fees.receipt import _draw_logo, _fmt_date, _text, rupees

MAX_ROWS = 40


def _half_days(units: int) -> str:
    return f"{units / 2:g} day(s)"


def _rows(c: Canvas, x: float, y: float, rows: list[tuple[str, str]], width: float) -> float:
    for label, amount in rows[:MAX_ROWS]:
        _text(c, x, y, label[:60], 10)
        _text(c, x + width, y, amount, 10, align="right")
        y -= 6 * mm
    return y


def build_payslip_pdf(d: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    width, height = A4
    c = Canvas(buf, pagesize=A4)
    c.setTitle(f"Payslip {calendar.month_name[d['month']]} {d['year']}")
    margin = 18 * mm
    right = width - margin
    c.setLineWidth(1)
    c.rect(margin / 2, margin / 2, width - margin, height - margin)

    _draw_logo(c, d.get("logo_png"), margin, height - margin - 2 * mm)

    y = height - margin - 6 * mm
    _text(c, width / 2, y, str(d["school_name"])[:80], 16, bold=True, align="center")
    y -= 7 * mm
    _text(c, width / 2, y, "PAYSLIP", 11, align="center")
    y -= 5 * mm
    c.line(margin, y, right, y)
    y -= 9 * mm

    details = [
        ("Employee", d["full_name"]),
        ("Employee code", d["employee_code"] or "-"),
        ("Designation", d["designation"] or "-"),
        ("Branch", d["branch_name"]),
        ("Pay period", f"{calendar.month_name[d['month']]} {d['year']}"),
        ("Status", str(d["status"]).upper()),
    ]
    for label, value in details:
        _text(c, margin, y, label, 9)
        _text(c, margin + 40 * mm, y, str(value)[:70], 10, bold=True)
        y -= 6 * mm

    y -= 3 * mm
    c.line(margin, y, right, y)
    y -= 8 * mm

    earnings = [
        (ln["name"], rupees(ln["amount_paise"])) for ln in d["lines"] if ln["kind"] == "earning"
    ]
    deductions = [
        (ln["name"], rupees(ln["amount_paise"])) for ln in d["lines"] if ln["kind"] == "deduction"
    ]
    _text(c, margin, y, "Earnings", 11, bold=True)
    _text(c, width / 2 + 4 * mm, y, "Deductions", 11, bold=True)
    y -= 7 * mm
    top = y
    left_end = _rows(c, margin, top, earnings, (width / 2 - margin - 6 * mm))
    right_end = _rows(c, width / 2 + 4 * mm, top, deductions, (right - width / 2 - 4 * mm))
    y = min(left_end, right_end) - 2 * mm
    c.line(margin, y, right, y)
    y -= 8 * mm

    totals = [
        ("Gross pay", rupees(d["gross_paise"])),
        ("Total deductions", rupees(d["deductions_paise"])),
        (
            f"Loss of pay ({_half_days(d['unpaid_half_days'])} unpaid)",
            rupees(d["loss_of_pay_paise"]),
        ),
    ]
    for label, value in totals:
        _text(c, margin, y, label, 10)
        _text(c, right, y, value, 10, align="right")
        y -= 6 * mm

    y -= 2 * mm
    c.line(margin, y, right, y)
    y -= 9 * mm
    _text(c, margin, y, "Net pay", 13, bold=True)
    _text(c, right, y, rupees(d["net_paise"]), 13, bold=True, align="right")
    y -= 12 * mm

    if d["paid_on"] is not None:
        mode = str(d["payment_mode"] or "").upper()
        _text(c, margin, y, f"Paid on {_fmt_date(d['paid_on'])} by {mode}", 10)
    else:
        _text(c, margin, y, "Not yet paid", 10)
    c.showPage()
    c.save()
    return buf.getvalue()
