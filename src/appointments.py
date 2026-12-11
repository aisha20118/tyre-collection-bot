"""
Appointment slot logic for Dein Reifenprofi.

Rules:
- Base: Langenhahner Str. 40, 56457 Westerburg
- Hours: Mon-Fri 09:00-17:00 (Sat optional)
- Van capacity: 250 tyres per round
- MAX 2 ROUNDS PER DAY (morning 09:00, afternoon 13:00)
- Multiple customers can share one round if nearby and combined tyres <= 250
- Radius: max 150 km from Westerburg (enforced via real distance, not estimate)
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from geopy.distance import geodesic

from .database import booked_rounds_for_day, booked_tyres_for_slot, get_appointments_for_date, init_db, insert_appointment
from .models import LeadData

SLOT_CAPACITY = 250    # max tyres per round
MAX_ROUNDS_PER_DAY = 2
MORNING = "09:00"
AFTERNOON = "13:00"
LOOKAHEAD_DAYS = 14
INCLUDE_SATURDAY = False


def _is_working_day(d: date) -> bool:
    if d.weekday() == 6:
        return False
    if d.weekday() == 5:
        return INCLUDE_SATURDAY
    return True


def get_available_slots(tyre_count: int = 0, count: int = 3) -> list[dict]:
    """
    Return next available slots that can fit tyre_count tyres.
    Respects both per-slot tyre capacity AND the 2-rounds-per-day hard cap.
    """
    init_db()
    results = []
    today = date.today()

    for offset in range(1, LOOKAHEAD_DAYS + 1):
        d = today + timedelta(days=offset)
        if not _is_working_day(d):
            continue
        date_str = d.isoformat()

        # Hard cap: skip if both rounds are already in use
        if booked_rounds_for_day(date_str) >= MAX_ROUNDS_PER_DAY:
            continue

        for slot_time in (MORNING, AFTERNOON):
            booked = booked_tyres_for_slot(date_str, slot_time)
            remaining = SLOT_CAPACITY - booked
            if remaining >= max(tyre_count, 1):
                results.append({
                    "slot_date": date_str,
                    "slot_time": slot_time,
                    "remaining": remaining,
                    "label": _slot_label(d, slot_time),
                })
            if len(results) == count:
                return results

    return results


def _slot_label(d: date, slot_time: str) -> str:
    DE_DAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
    DE_MONTHS = ["", "Jan", "Feb", "Mar", "Apr", "Mai", "Jun",
                 "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
    day_name = DE_DAYS[d.weekday()]
    month = DE_MONTHS[d.month]
    session = "Vormittag (09-12 Uhr)" if slot_time == MORNING else "Nachmittag (13-17 Uhr)"
    return f"{day_name}, {d.day}. {month} - {session}"


def format_slots_message(slots: list[dict]) -> str:
    if not slots:
        return (
            "Im Moment sind leider keine freien Termine in den naechsten 2 Wochen "
            "verfuegbar. Melde dich gerne spaeter nochmal! 🙏"
        )
    lines = ["Hier sind die naechsten freien Abholtermine 📅:\n"]
    for i, s in enumerate(slots, 1):
        lines.append(f"{i}.  {s['label']}")
    lines.append("\nEinfach die Nummer tippen oder einen Wunschtermin nennen!")
    return "\n".join(lines)


def format_slots_for_context(slots: list[dict]) -> str:
    return " | ".join(
        f"{i}. {s['slot_date']} {s['slot_time']} ({s['label']})"
        for i, s in enumerate(slots, 1)
    )


def book_appointment(
    lead: LeadData,
    chat_id: int,
    lat: float | None = None,
    lon: float | None = None,
    distanz_km: float | None = None,
) -> int:
    """Save a confirmed appointment. Returns the new row ID."""
    init_db()
    slot_date, slot_time = _parse_termin(lead.Termin)
    row = {
        "chat_id": chat_id,
        "kundenname": lead.Kundenname,
        "email": lead.E_Mail,
        "telefonnummer": lead.Telefonnummer,
        "adresse": lead.Adresse,
        "menge": lead.Menge or 0,
        "reifenart": lead.Reifenart,
        "fahrzeugtyp": lead.Fahrzeugtyp,
        "ladehilfe": int(lead.Ladehilfe_vorhanden) if lead.Ladehilfe_vorhanden is not None else None,
        "anlieferung": int(lead.Anlieferung) if lead.Anlieferung is not None else None,
        "gesamtpreis": lead.Gesamtpreis,
        "lat": lat,
        "lon": lon,
        "distanz_km": distanz_km or lead.Distanz_km,
        "kundentyp": lead.Kundentyp,
        "slot_date": slot_date,
        "slot_time": slot_time,
    }
    return insert_appointment(row)


def find_nearby_appointments(
    lat: float,
    lon: float,
    radius_km: float = 30,
    days_ahead: int = 14,
) -> list[dict]:
    """
    Return upcoming booked appointments within radius_km of (lat, lon).
    Used to decide whether a new customer can be combined into an existing round.
    """
    init_db()
    today = date.today()
    cutoff = today + timedelta(days=days_ahead)
    customer_coords = (lat, lon)
    nearby = []

    for offset in range(days_ahead + 1):
        d = today + timedelta(days=offset)
        for appt in get_appointments_for_date(d.isoformat()):
            if appt.get("lat") is None or appt.get("lon") is None:
                continue
            existing_coords = (appt["lat"], appt["lon"])
            dist = geodesic(customer_coords, existing_coords).km
            if dist <= radius_km:
                appt["distance_to_new_customer_km"] = round(dist, 1)
                nearby.append(appt)

    return sorted(nearby, key=lambda x: x["distance_to_new_customer_km"])


def _parse_termin(termin: str | None) -> tuple[str, str]:
    if not termin:
        return (date.today() + timedelta(days=1)).isoformat(), MORNING
    try:
        dt = datetime.strptime(termin.strip(), "%Y-%m-%d %H:%M")
        slot_time = MORNING if dt.hour < 13 else AFTERNOON
        return dt.date().isoformat(), slot_time
    except ValueError:
        return (date.today() + timedelta(days=1)).isoformat(), MORNING
