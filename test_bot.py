"""
Multi-turn conversation test — simulates a real WhatsApp/Telegram exchange.
Run: python test_bot.py
"""
import json
import sys
import os
from pathlib import Path
from dotenv import load_dotenv

sys.stdout.reconfigure(encoding="utf-8")
load_dotenv(Path(__file__).parent / ".env")
sys.path.insert(0, os.path.dirname(__file__))

from src.extractor import extract_lead

CONVERSATION = [
    "hallo, ich hab hier ein haufen alte reifen rumliegen",
    "bin eine werkstatt in frankfurt, ca 80 stück pkw reifen",
    "ja die sind auf felgen, ich heiß Klaus Berger",
    "meine email ist k.berger@autowerkstatt-ffm.de, wann können sie kommen?",
]


def divider(label: str) -> None:
    print(f"\n{'='*60}")
    print(f"  {label}")
    print("=" * 60)


if __name__ == "__main__":
    history: list[dict] = []

    for i, user_msg in enumerate(CONVERSATION, 1):
        divider(f"TURN {i} — KUNDE")
        print(user_msg)

        result = extract_lead(user_msg, history=history)

        history += [
            {"role": "user", "content": user_msg},
            {"role": "assistant", "content": result.reply},
        ]

        print(f"\n--- BOT REPLY ---")
        print(result.reply)
        print(f"\n--- EXTRACTED DATA (Status: {result.data.Status}) ---")
        print(json.dumps(result.data.model_dump(), indent=2, ensure_ascii=False))

    divider("DONE")
