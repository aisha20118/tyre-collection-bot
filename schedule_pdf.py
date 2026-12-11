"""
Generate the daily driver schedule as a printable PDF.

Usage:
  python schedule_pdf.py              # today's schedule
  python schedule_pdf.py 2026-06-16   # specific date
  python schedule_pdf.py --week       # full week from today (Mon-Fri)

Output: schedule_YYYY-MM-DD.pdf  (or schedule_week_YYYY-MM-DD.pdf)
"""
from __future__ import annotations

import sys
import os
from datetime import date, datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from fpdf import FPDF, XPos, YPos

load_dotenv(Path(__file__).parent / ".env")
sys.path.insert(0, str(Path(__file__).parent))

from src.database import get_appointments_for_date, init_db

COMPANY = "Dein Reifenprofi"
BASE_ADDRESS = "Langenhahner Str. 40, 56457 Westerburg"
VAN_CAPACITY = 250

DE_DAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
DE_MONTHS = [
    "", "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
]


def format_date_de(d: date) -> str:
    return f"{DE_DAYS[d.weekday()]}, {d.day}. {DE_MONTHS[d.month]} {d.year}"


def format_bool(val) -> str:
    if val is None:
        return "—"
    return "Ja" if val else "Nein"


class SchedulePDF(FPDF):
    def __init__(self, target_date: date):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.target_date = target_date
        self.set_auto_page_break(auto=True, margin=20)
        self.set_margins(15, 15, 15)

    def header(self):
        self.set_font("Helvetica", "B", 14)
        self.cell(0, 8, COMPANY, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_font("Helvetica", "", 9)
        self.set_text_color(120, 120, 120)
        self.cell(0, 5, f"Basis: {BASE_ADDRESS}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_text_color(0, 0, 0)
        self.ln(2)
        self.set_draw_color(220, 220, 220)
        self.line(15, self.get_y(), 195, self.get_y())
        self.ln(4)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(160, 160, 160)
        self.cell(
            0, 5,
            f"Gedruckt: {datetime.now().strftime('%d.%m.%Y %H:%M')}  |  Seite {self.page_no()}",
            align="C",
        )
        self.set_text_color(0, 0, 0)


def _draw_slot_block(pdf: FPDF, slot_label: str, stops: list[dict], slot_total: int) -> None:
    # Slot header bar
    pdf.set_fill_color(30, 30, 30)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(
        0, 7, f"  {slot_label}   ({slot_total} Reifen / {VAN_CAPACITY} Kapazitat)",
        fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT,
    )
    pdf.set_text_color(0, 0, 0)
    pdf.ln(2)

    if not stops:
        pdf.set_font("Helvetica", "I", 9)
        pdf.set_text_color(150, 150, 150)
        pdf.cell(0, 6, "  Keine Abholungen für diesen Slot.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_text_color(0, 0, 0)
        pdf.ln(4)
        return

    for i, appt in enumerate(stops, 1):
        # Stop number badge
        pdf.set_fill_color(245, 245, 245)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(8, 8, str(i), border=0, fill=True, align="C")
        pdf.set_font("Helvetica", "B", 10)
        name = appt.get("kundenname") or "—"
        pdf.cell(0, 8, f"  {name}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        # Detail rows
        details = [
            ("Adresse",    appt.get("adresse") or "—"),
            ("Reifen",     f"{appt.get('menge', 0)}x  {appt.get('reifenart') or '—'}  |  Fahrzeug: {appt.get('fahrzeugtyp') or '—'}"),
            ("Ladehilfe",  format_bool(appt.get("ladehilfe"))),
            ("Anlieferung",format_bool(appt.get("anlieferung"))),
            ("Telefon",    appt.get("telefonnummer") or "—"),
            ("E-Mail",     appt.get("email") or "—"),
            ("Preis",      f"{appt.get('gesamtpreis'):.2f} EUR netto" if appt.get("gesamtpreis") else "—"),
        ]
        pdf.set_font("Helvetica", "", 9)
        for label, value in details:
            pdf.set_x(23)
            pdf.set_text_color(100, 100, 100)
            pdf.cell(28, 5, f"{label}:")
            pdf.set_text_color(0, 0, 0)
            pdf.cell(0, 5, value, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        # Separator
        pdf.set_draw_color(230, 230, 230)
        pdf.line(23, pdf.get_y() + 1, 195, pdf.get_y() + 1)
        pdf.ln(5)

    pdf.ln(4)


def _draw_summary(pdf: FPDF, all_stops: list[dict], target_date: date) -> None:
    total_tyres = sum(a.get("menge", 0) for a in all_stops)
    runs = -(-total_tyres // VAN_CAPACITY)  # ceiling division

    pdf.set_fill_color(240, 248, 240)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(0, 6, f"  Tagesübersicht: {len(all_stops)} Stopps  |  {total_tyres} Reifen gesamt  |  ca. {runs} Fahrt(en)", fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(2)


def generate_pdf_for_date(target_date: date) -> Path:
    appointments = get_appointments_for_date(target_date.isoformat())

    morning = [a for a in appointments if a["slot_time"] == "09:00"]
    afternoon = [a for a in appointments if a["slot_time"] == "13:00"]
    morning_total = sum(a.get("menge", 0) for a in morning)
    afternoon_total = sum(a.get("menge", 0) for a in afternoon)

    pdf = SchedulePDF(target_date)
    pdf.add_page()

    # Date heading
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, format_date_de(target_date), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(2)

    _draw_summary(pdf, appointments, target_date)
    pdf.ln(4)

    _draw_slot_block(pdf, "VORMITTAG  09:00 - 12:00", morning, morning_total)
    _draw_slot_block(pdf, "NACHMITTAG  13:00 - 17:00", afternoon, afternoon_total)

    out_path = Path(__file__).parent / f"schedule_{target_date.isoformat()}.pdf"
    pdf.output(str(out_path))
    return out_path


def generate_week_pdf(start: date) -> Path:
    """One PDF covering the full Mon-Fri week from `start`."""
    pdf_paths = []
    d = start
    while d.weekday() != 0:  # rewind to Monday
        d -= timedelta(days=1)

    # Collect all days Mon-Fri
    days = [d + timedelta(days=i) for i in range(5)]

    # Build combined PDF
    combined = SchedulePDF(start)
    for day in days:
        appointments = get_appointments_for_date(day.isoformat())
        morning = [a for a in appointments if a["slot_time"] == "09:00"]
        afternoon = [a for a in appointments if a["slot_time"] == "13:00"]
        morning_total = sum(a.get("menge", 0) for a in morning)
        afternoon_total = sum(a.get("menge", 0) for a in afternoon)

        combined.add_page()
        combined.set_font("Helvetica", "B", 16)
        combined.cell(0, 10, format_date_de(day), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        combined.ln(2)
        _draw_summary(combined, appointments, day)
        combined.ln(4)
        _draw_slot_block(combined, "VORMITTAG  09:00 - 12:00", morning, morning_total)
        _draw_slot_block(combined, "NACHMITTAG  13:00 - 17:00", afternoon, afternoon_total)

    out_path = Path(__file__).parent / f"schedule_week_{days[0].isoformat()}.pdf"
    combined.output(str(out_path))
    return out_path


if __name__ == "__main__":
    init_db()

    args = sys.argv[1:]

    if "--week" in args:
        ref = date.today()
        out = generate_week_pdf(ref)
        print(f"Week PDF: {out}")

    elif args:
        try:
            target = date.fromisoformat(args[0])
        except ValueError:
            print(f"Invalid date: {args[0]}. Use YYYY-MM-DD.")
            sys.exit(1)
        out = generate_pdf_for_date(target)
        print(f"Schedule PDF: {out}")

    else:
        out = generate_pdf_for_date(date.today())
        print(f"Schedule PDF: {out}")
