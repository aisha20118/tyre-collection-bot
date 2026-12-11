"""
Review conversation logs in a readable format.

Usage:
  python review_logs.py              # today's log
  python review_logs.py 2026-06-13   # specific date
  python review_logs.py --all        # all logs combined
  python review_logs.py --errors     # only turns where something went wrong
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

LOG_DIR = Path(__file__).parent / "logs"

STATUS_EMOJI = {
    "PENDING":       "🔄",
    "COMPLETE":      "✅",
    "REJECTED":      "❌",
    "MANUAL_REVIEW": "👀",
    None:            "❓",
}


def load_lines(date_str: str | None = None, errors_only: bool = False) -> list[dict]:
    if date_str:
        files = [LOG_DIR / f"conversations_{date_str}.jsonl"]
    else:
        files = sorted(LOG_DIR.glob("conversations_*.jsonl"))

    lines = []
    for f in files:
        if not f.exists():
            print(f"No log found: {f.name}")
            continue
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        entry = json.loads(line)
                        if errors_only and not entry.get("error"):
                            continue
                        lines.append(entry)
                    except json.JSONDecodeError:
                        pass
    return lines


def print_report(lines: list[dict]) -> None:
    if not lines:
        print("No log entries found.")
        return

    # Group by chat_id
    chats: dict[str, list[dict]] = defaultdict(list)
    for entry in lines:
        chats[entry["chat_id"]].append(entry)

    total_turns = len(lines)
    errors = [l for l in lines if l.get("error")]
    complete = [l for l in lines if l.get("status") == "COMPLETE"]
    rejected = [l for l in lines if l.get("status") == "REJECTED"]

    print("=" * 70)
    print(f"  CONVERSATION LOG REVIEW")
    print(f"  {total_turns} turns  |  {len(chats)} chats  |  "
          f"{len(complete)} completed  |  {len(rejected)} rejected  |  {len(errors)} errors")
    print("=" * 70)

    for chat_id, turns in chats.items():
        channel = turns[0].get("channel", "?").upper()
        final = turns[-1]
        status = final.get("status")
        emoji = STATUS_EMOJI.get(status, "❓")

        print(f"\n{emoji} Chat {chat_id} [{channel}]  —  {len(turns)} turns  —  Status: {status}")
        rechnung_flag = "  📄 RECHNUNG/NACHWEIS GEWÜNSCHT" if final.get("rechnung_gewuenscht") else ""
        print(f"   Name: {final.get('kundenname') or '—'}  |  "
              f"Ort: {final.get('adresse') or '—'}  |  "
              f"Menge: {final.get('menge') or '—'}  |  "
              f"Distanz: {final.get('distanz_km') or '—'} km  |  "
              f"Typ: {final.get('kundentyp') or '—'}")
        if final.get("rechnung_gewuenscht") or final.get("email"):
            print(f"   📧 E-Mail: {final.get('email') or '(noch nicht erfasst)'}  |  "
                  f"Tel: {final.get('telefonnummer') or '—'}{rechnung_flag}")
        print()

        for i, t in enumerate(turns, 1):
            err = f"  ⚠️  ERROR: {t['error']}" if t.get("error") else ""
            print(f"  [{i}] KUNDE:   {t['user'][:90]}")
            print(f"      MELANIE: {t['melanie'][:90]}{err}")
            if i < len(turns):
                print()

        print("-" * 70)

    # Flag potential issues
    issues = []
    for chat_id, turns in chats.items():
        if len(turns) >= 6 and turns[-1].get("status") == "PENDING":
            issues.append(f"  ⚠️  Chat {chat_id}: {len(turns)} turns and still PENDING — bot may be stuck")
        if any(t.get("error") for t in turns):
            issues.append(f"  ⚠️  Chat {chat_id}: has errors — check above")

    # Flag Rechnung requests separately so they never get missed
    rechnung_chats = [
        entry for entry in lines
        if entry.get("rechnung_gewuenscht") and entry.get("email")
    ]
    seen = set()
    rechnung_unique = [
        e for e in rechnung_chats
        if not (e["chat_id"] in seen or seen.add(e["chat_id"]))
    ]
    if rechnung_unique:
        print("\n📄 RECHNUNG / ENTSORGUNGSNACHWEIS VERSENDEN AN:")
        for e in rechnung_unique:
            print(f"  {e['kundenname'] or e['chat_id']:30s}  📧 {e['email']}  |  Tel: {e.get('telefonnummer') or '—'}")
        print()

    if issues:
        print("\nFLAGGED FOR REVIEW:")
        for issue in issues:
            print(issue)
        print()


if __name__ == "__main__":
    args = sys.argv[1:]

    if "--errors" in args:
        lines = load_lines(errors_only=True)
    elif "--all" in args:
        lines = load_lines()
    elif args:
        lines = load_lines(date_str=args[0])
    else:
        from datetime import date
        lines = load_lines(date_str=date.today().isoformat())

    sys.stdout.reconfigure(encoding="utf-8")
    print_report(lines)
