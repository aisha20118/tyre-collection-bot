"""
Register the Telegram webhook with one command.

Usage:
  python setup_webhook.py https://your-domain.com

For local testing with ngrok (ngrok.exe is already in this folder):
  Terminal 1:  uvicorn main:app --port 8000
  Terminal 2:  .\ngrok.exe http 8000
               (copy the  https://xxxx.ngrok-free.app  URL shown)
  Terminal 3:  python setup_webhook.py https://xxxx.ngrok-free.app

To check current webhook:  python setup_webhook.py --info
To delete webhook:         python setup_webhook.py --delete
"""
import sys
import os
import httpx
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
if not TOKEN:
    print("ERROR: TELEGRAM_BOT_TOKEN not found in .env")
    sys.exit(1)

API = f"https://api.telegram.org/bot{TOKEN}"


def info():
    r = httpx.get(f"{API}/getWebhookInfo")
    data = r.json()
    w = data.get("result", {})
    print(f"URL:            {w.get('url') or '(none)'}")
    print(f"Pending updates: {w.get('pending_update_count', 0)}")
    print(f"Last error:     {w.get('last_error_message') or '(none)'}")


def delete():
    r = httpx.post(f"{API}/deleteWebhook")
    print(r.json())


def set_webhook(base_url: str):
    url = base_url.rstrip("/") + "/webhook/telegram"
    r = httpx.post(f"{API}/setWebhook", json={"url": url, "drop_pending_updates": True})
    result = r.json()
    if result.get("ok"):
        print(f"Webhook set: {url}")
    else:
        print(f"Failed: {result}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)

    arg = sys.argv[1]
    if arg == "--info":
        info()
    elif arg == "--delete":
        delete()
    else:
        set_webhook(arg)
