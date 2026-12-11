"""
Telegram intake layer — Phase 1 (training & testing).
Replace with whatsapp_bot.py when WhatsApp Cloud API is activated.
All business logic lives in extractor.py / appointments.py / geocoder.py.
"""
import json
import logging
import os
import httpx
from dotenv import load_dotenv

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

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
BASE_URL = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

init_db()

# ── per-chat state ─────────────────────────────────────────────────────────────
# Conversation history
conversations: dict[int, list[dict]] = {}

# Slot offers waiting for customer selection
pending_slots: dict[int, list[dict]] = {}

# Real geocoded distance — stored after first geocoding, injected every turn
known_distance: dict[int, float] = {}          # chat_id → km
known_coords:   dict[int, tuple[float, float]] = {}   # chat_id → (lat, lon)

# Last known address so we only re-geocode when the address changes
last_address: dict[int, str] = {}

# Accumulated lead data — merged after every turn, injected as context so Claude never forgets fields
accumulated_data: dict[int, dict] = {}

MAX_HISTORY = 20
# ──────────────────────────────────────────────────────────────────────────────


def send_message(chat_id: int, text: str) -> None:
    httpx.post(
        f"{BASE_URL}/sendMessage",
        json={"chat_id": chat_id, "text": text},
    )


def _try_geocode(chat_id: int, address: str) -> None:
    """Geocode address and cache result. Called after reply is sent (non-blocking feel)."""
    if not address or address == last_address.get(chat_id):
        return
    last_address[chat_id] = address
    lat, lon, dist = coords_for_address(address)
    if dist is not None:
        known_distance[chat_id] = dist
        known_coords[chat_id] = (lat, lon)
        log.info("Geocoded chat %s: %r → %.1f km", chat_id, address, dist)
    else:
        log.warning("Geocode failed for chat %s: %r", chat_id, address)


def handle_update(update: dict) -> None:
    message = update.get("message") or update.get("edited_message")
    if not message:
        return

    chat_id = message["chat"]["id"]
    text = message.get("text", "").strip()
    sender_phone = None  # Telegram doesn't expose phone numbers

    if not text:
        return

    # ── slash commands ──────────────────────────────────────────────────────
    if text == "/start":
        for store in (conversations, pending_slots, known_distance, known_coords, last_address, accumulated_data):
            store.pop(chat_id, None)
        send_message(
            chat_id,
            "Hallo! Ich bin Melanie Weber vom Kundenservice von Dein Reifenprofi 🚗♻️\n"
            "Ich organisiere heute deine Reifenabholung. Damit ich direkt starten kann, schreib mir bitte kurz:\n\n"
            "1️⃣ Wie viele Reifen möchtest du abgeben?\n"
            "2️⃣ Wo (PLZ oder Ort) sollen wir sie abholen?\n\n"
            "Ich kümmere mich um den kompletten Rest für dich!",
        )
        return

    if text == "/reset":
        for store in (conversations, pending_slots, known_distance, known_coords, last_address):
            store.pop(chat_id, None)
        send_message(chat_id, "Gespräch zurückgesetzt. Wie kann ich helfen? 👋")
        return

    if text.startswith("/"):
        return

    log.info("Chat %s: %s", chat_id, text[:80])

    history = conversations.get(chat_id, [])

    # ── build augmented text (inject real distance + slot context) ───────────
    context_lines = []

    if chat_id in known_distance:
        dist = known_distance[chat_id]
        mins = drive_time_minutes(dist)
        context_lines.append(
            f"[DISTANZ: {dist:.1f} km / ~{mins} min Fahrtzeit von Westerburg (gemessen)]"
        )
        # Check for combinable nearby bookings
        if chat_id in known_coords:
            lat, lon = known_coords[chat_id]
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

    if chat_id in pending_slots:
        slot_ctx = format_slots_for_context(pending_slots.pop(chat_id))
        context_lines.append(f"[TERMINE: {slot_ctx}]")

    # Inject previously accumulated lead data so Claude never forgets extracted fields
    if chat_id in accumulated_data:
        context_lines.append(
            f"[BEKANNTE_DATEN: {json.dumps(accumulated_data[chat_id], ensure_ascii=False)}]"
        )

    augmented_text = text
    if context_lines:
        augmented_text = text + "\n\n" + "\n".join(context_lines)

    try:
        result = extract_lead(augmented_text, history=history, telefonnummer=sender_phone)

        # Merge non-null fields into accumulated data store
        new_data = {k: v for k, v in result.data.model_dump().items() if v is not None}
        accumulated_data[chat_id] = {**accumulated_data.get(chat_id, {}), **new_data}

        # Update history with original (clean) text
        history = history + [
            {"role": "user", "content": text},
            {"role": "assistant", "content": result.reply},
        ]
        conversations[chat_id] = history[-MAX_HISTORY:]

        log.info(
            "Chat %s | Status=%s | Typ=%s | Menge=%s | Distanz=%s km | Termin=%s",
            chat_id,
            result.data.Status,
            result.data.Kundentyp,
            result.data.Menge,
            result.data.Distanz_km or known_distance.get(chat_id, "?"),
            result.data.Termin,
        )

        send_message(chat_id, result.reply)
        log_turn("telegram", chat_id, text, result.reply, result.data.model_dump())

        # ── post-reply actions ──────────────────────────────────────────────
        # Geocode newly extracted address (after reply so customer isn't waiting)
        if result.data.Adresse:
            _try_geocode(chat_id, result.data.Adresse)

        if result.data.Status == "COMPLETE":
            if result.data.Termin:
                lat, lon = known_coords.get(chat_id, (None, None))
                dist = known_distance.get(chat_id)
                appt_id = book_appointment(result.data, chat_id, lat=lat, lon=lon, distanz_km=dist)
                log.info("Termin gebucht: ID=%s Chat=%s Adresse=%s", appt_id, chat_id, result.data.Adresse)
            else:
                slots = get_available_slots(tyre_count=result.data.Menge or 0, count=3)
                pending_slots[chat_id] = slots
                send_message(chat_id, format_slots_message(slots))

        elif result.data.Status == "REJECTED":
            for store in (conversations, pending_slots, known_distance, known_coords, last_address):
                store.pop(chat_id, None)
            log.info("Lead rejected: Chat=%s", chat_id)

    except Exception as exc:
        log.error("Error Chat %s: %s", chat_id, exc, exc_info=True)
        log_turn("telegram", chat_id, text, "", {}, error=str(exc))
        send_message(
            chat_id,
            "Entschuldigung, da ist kurz etwas schiefgelaufen. "
            "Bitte nochmal versuchen! 🙏",
        )
