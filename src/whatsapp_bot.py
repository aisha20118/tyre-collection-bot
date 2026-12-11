"""
WhatsApp Cloud API layer — Phase 1b.
Drop-in replacement for telegram_bot.py.
All business logic (extractor, appointments, geocoder) is channel-agnostic.
"""
import hashlib
import hmac
import logging
import os

import httpx
from dotenv import load_dotenv

from .appointments import (
    book_appointment,
    format_slots_for_context,
    format_slots_message,
    get_available_slots,
)
from .appointments import (
    book_appointment,
    find_nearby_appointments,
    format_slots_for_context,
    format_slots_message,
    get_available_slots,
)
from .database import init_db
from .extractor import extract_lead
from .geocoder import coords_for_address, drive_time_minutes
from .logger import log_turn

load_dotenv()

ACCESS_TOKEN      = os.getenv("WHATSAPP_ACCESS_TOKEN")
PHONE_NUMBER_ID   = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
VERIFY_TOKEN      = os.getenv("WHATSAPP_VERIFY_TOKEN")
APP_SECRET        = os.getenv("WHATSAPP_APP_SECRET")
GRAPH_VERSION     = os.getenv("WHATSAPP_GRAPH_VERSION", "v21.0")
API_URL           = f"https://graph.facebook.com/{GRAPH_VERSION}/{PHONE_NUMBER_ID}/messages"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

init_db()

# ── per-chat state (keyed by WhatsApp phone number) ───────────────────────────
conversations:  dict[str, list[dict]] = {}
pending_slots:  dict[str, list[dict]] = {}
known_distance: dict[str, float]      = {}
known_coords:   dict[str, tuple]      = {}
last_address:   dict[str, str]        = {}

MAX_HISTORY = 20
# ─────────────────────────────────────────────────────────────────────────────


def verify_signature(body: bytes, signature_header: str) -> bool:
    """Verify X-Hub-Signature-256 from Meta to confirm request is genuine."""
    if not APP_SECRET or not signature_header:
        return False
    expected = "sha256=" + hmac.new(
        APP_SECRET.encode(), body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header)


def send_message(to: str, text: str) -> None:
    """Send a WhatsApp text message via the Cloud API."""
    r = httpx.post(
        API_URL,
        headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
        json={
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "text",
            "text": {"body": text},
        },
        timeout=10,
    )
    if r.status_code != 200:
        log.error("WhatsApp send failed %s: %s", r.status_code, r.text[:200])


def _try_geocode(phone: str, address: str) -> None:
    if not address or address == last_address.get(phone):
        return
    last_address[phone] = address
    lat, lon, dist = coords_for_address(address)
    if dist is not None:
        known_distance[phone] = dist
        known_coords[phone] = (lat, lon)
        log.info("Geocoded %s: %r -> %.1f km", phone, address, dist)
    else:
        log.warning("Geocode failed %s: %r", phone, address)


def handle_message(phone: str, text: str) -> None:
    """Process a single inbound WhatsApp text message."""
    text = text.strip()
    if not text:
        return

    log.info("WA %s: %s", phone, text[:80])

    # /start and /reset work the same as on Telegram
    if text.lower() in ("/start", "start"):
        for store in (conversations, pending_slots, known_distance, known_coords, last_address):
            store.pop(phone, None)
        send_message(
            phone,
            "Hallo! Ich bin Melanie Weber vom Kundenservice von Dein Reifenprofi \U0001f697♻️\n"
            "Ich organisiere heute deine Reifenabholung. Schreib mir kurz:\n\n"
            "1️⃣ Wie viele Reifen mochtest du abgeben?\n"
            "2️⃣ Wo (PLZ oder Ort) sollen wir sie abholen?\n\n"
            "Ich kummere mich um den kompletten Rest!",
        )
        return

    if text.lower() == "/reset":
        for store in (conversations, pending_slots, known_distance, known_coords, last_address):
            store.pop(phone, None)
        send_message(phone, "Gesprach zuruckgesetzt. Wie kann ich helfen? \U0001f44b")
        return

    history = conversations.get(phone, [])

    # Inject real distance + pending slot context
    context_lines = []
    if phone in known_distance:
        dist = known_distance[phone]
        mins = drive_time_minutes(dist)
        context_lines.append(
            f"[DISTANZ: {dist:.1f} km / ~{mins} min Fahrtzeit von Westerburg (gemessen)]"
        )
        if phone in known_coords:
            lat, lon = known_coords[phone]
            nearby = find_nearby_appointments(lat, lon, radius_km=30)
            if nearby:
                n = nearby[0]
                combined = sum(x["menge"] for x in nearby)
                context_lines.append(
                    f"[KOMBINIERBAR: Ja - {n['menge']} Reifen bereits in "
                    f"{n['distance_to_new_customer_km']} km Entfernung fuer "
                    f"{n['slot_date']} {n['slot_time']} gebucht. "
                    f"Kombiniert waeren das {combined} Reifen]"
                )
    if phone in pending_slots:
        slot_ctx = format_slots_for_context(pending_slots.pop(phone))
        context_lines.append(f"[TERMINE: {slot_ctx}]")

    augmented = text + ("\n\n" + "\n".join(context_lines) if context_lines else "")

    try:
        result = extract_lead(augmented, history=history, telefonnummer=f"+{phone}")

        history = history + [
            {"role": "user", "content": text},
            {"role": "assistant", "content": result.reply},
        ]
        conversations[phone] = history[-MAX_HISTORY:]

        log.info(
            "WA %s | Status=%s | Typ=%s | Menge=%s | Distanz=%s km",
            phone,
            result.data.Status,
            result.data.Kundentyp,
            result.data.Menge,
            result.data.Distanz_km or known_distance.get(phone, "?"),
        )

        send_message(phone, result.reply)
        log_turn("whatsapp", phone, text, result.reply, result.data.model_dump())

        # Geocode newly extracted address after reply
        if result.data.Adresse:
            _try_geocode(phone, result.data.Adresse)

        if result.data.Status == "COMPLETE":
            if result.data.Termin:
                lat, lon = known_coords.get(phone, (None, None))
                dist = known_distance.get(phone)
                appt_id = book_appointment(result.data, chat_id=0, lat=lat, lon=lon, distanz_km=dist)
                log.info("Termin gebucht: ID=%s WA=%s", appt_id, phone)
            else:
                slots = get_available_slots(tyre_count=result.data.Menge or 0, count=3)
                pending_slots[phone] = slots
                send_message(phone, format_slots_message(slots))

        elif result.data.Status == "REJECTED":
            for store in (conversations, pending_slots, known_distance, known_coords, last_address):
                store.pop(phone, None)
            log.info("Lead rejected WA=%s", phone)

    except Exception as exc:
        log.error("Error WA %s: %s", phone, exc, exc_info=True)
        log_turn("whatsapp", phone, text, "", {}, error=str(exc))
        send_message(
            phone,
            "Entschuldigung, da ist kurz etwas schiefgelaufen. "
            "Bitte nochmal versuchen! \U0001f64f",
        )


def handle_webhook(payload: dict) -> None:
    """Parse the full Meta webhook payload and dispatch each message."""
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            if change.get("field") != "messages":
                continue
            value = change.get("value", {})
            for message in value.get("messages", []):
                if message.get("type") != "text":
                    continue  # ignore images, voice notes etc for now
                phone = message["from"]
                text  = message["text"]["body"]
                handle_message(phone, text)
