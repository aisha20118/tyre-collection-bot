import logging
import os
from pathlib import Path

from fastapi import FastAPI, Request, Response
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env", override=True)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

app = FastAPI(title="Dein Reifenprofi Bot")

# ── Telegram (Phase 1 — only loaded if token is present) ──────────────────────
_telegram_enabled = bool(os.getenv("TELEGRAM_BOT_TOKEN"))
if _telegram_enabled:
    from src.telegram_bot import handle_update as tg_handle
    log.info("Telegram webhook enabled")
else:
    log.info("Telegram token not set — Telegram webhook disabled")

# ── WhatsApp Cloud API (Phase 1b) ─────────────────────────────────────────────
_wa_enabled = bool(os.getenv("WHATSAPP_ACCESS_TOKEN"))
if _wa_enabled:
    from src.whatsapp_bot import handle_webhook as wa_handle, verify_signature
    _wa_verify_token = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
    log.info("WhatsApp webhook enabled (Phone Number ID: %s)", os.getenv("WHATSAPP_PHONE_NUMBER_ID"))
else:
    log.info("WhatsApp credentials not set — WhatsApp webhook disabled")


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "telegram": _telegram_enabled,
        "whatsapp": _wa_enabled,
    }


@app.post("/webhook/telegram")
async def telegram_webhook(request: Request):
    if not _telegram_enabled:
        return Response(status_code=404)
    update = await request.json()
    tg_handle(update)
    return Response(status_code=200)


@app.get("/webhook/whatsapp")
async def whatsapp_verify(request: Request):
    """Meta webhook verification handshake."""
    params = request.query_params
    if (
        params.get("hub.mode") == "subscribe"
        and params.get("hub.verify_token") == _wa_verify_token
    ):
        log.info("WhatsApp webhook verified successfully")
        return Response(content=params.get("hub.challenge", ""), media_type="text/plain")
    log.warning("WhatsApp webhook verification failed — token mismatch")
    return Response(status_code=403)


@app.post("/webhook/whatsapp")
async def whatsapp_webhook(request: Request):
    """Incoming WhatsApp messages from Meta."""
    if not _wa_enabled:
        return Response(status_code=404)

    body = await request.body()
    sig  = request.headers.get("X-Hub-Signature-256", "")

    if sig and not verify_signature(body, sig):
        # Log mismatch but do NOT block — re-enable hard reject in production
        log.warning("WhatsApp signature mismatch (proceeding anyway during dev)")

    payload = await request.json()
    wa_handle(payload)
    return Response(status_code=200)
