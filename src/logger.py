"""
Conversation logger for Dein Reifenprofi bot.
Saves every turn to logs/conversations_YYYY-MM-DD.jsonl
One JSON object per line — easy to read and easy to parse.
"""
import json
import logging
from datetime import datetime
from pathlib import Path

LOG_DIR = Path(__file__).parent.parent / "logs"

log = logging.getLogger(__name__)


def _log_path() -> Path:
    LOG_DIR.mkdir(exist_ok=True)
    return LOG_DIR / f"conversations_{datetime.now().strftime('%Y-%m-%d')}.jsonl"


def log_turn(
    channel: str,          # "telegram" or "whatsapp"
    chat_id: str | int,
    user_message: str,
    bot_reply: str,
    data: dict,            # result.data.model_dump()
    error: str | None = None,
) -> None:
    """Write one conversation turn to today's log file."""
    entry = {
        "ts":                   datetime.now().isoformat(timespec="seconds"),
        "channel":              channel,
        "chat_id":              str(chat_id),
        "user":                 user_message,
        "melanie":              bot_reply,
        "status":               data.get("Status"),
        "kundenname":           data.get("Kundenname"),
        "adresse":              data.get("Adresse"),
        "menge":                data.get("Menge"),
        "kundentyp":            data.get("Kundentyp"),
        "reifenart":            data.get("Reifenart"),
        "distanz_km":           data.get("Distanz_km"),
        "gesamtpreis":          data.get("Gesamtpreis"),
        "anlieferung":          data.get("Anlieferung"),
        "termin":               data.get("Termin"),
        "email":                data.get("E_Mail"),
        "rechnung_gewuenscht":  data.get("Rechnung_gewuenscht"),
        "telefonnummer":        data.get("Telefonnummer"),
        "error":                error,
    }
    try:
        with open(_log_path(), "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception as exc:
        log.warning("Failed to write conversation log: %s", exc)
