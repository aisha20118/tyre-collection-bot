import json
import sys
sys.path.insert(0, '.')
sys.stdout.reconfigure(encoding="utf-8")

from dotenv import load_dotenv
load_dotenv('.env', override=True)

from src.extractor import extract_lead
from src.geocoder import distance_from_address, drive_time_minutes

SEP = "=" * 65


def with_distance(msg, city):
    d = distance_from_address(city)
    if not d:
        return msg
    m = drive_time_minutes(d)
    return msg + f"\n\n[DISTANZ: {d:.1f} km / ~{m} min Fahrtzeit von Westerburg (gemessen)]"


def run_scenario(label, turns):
    print(f"\n{SEP}")
    print(f"SZENARIO: {label}")
    print(SEP)
    history = []
    accumulated = {}

    for user_msg in turns:
        print(f"\nKUNDE:   {user_msg.split(chr(10))[0]}")

        # Inject accumulated data as context (same as the real bot does)
        augmented = user_msg
        if accumulated:
            augmented += f"\n\n[BEKANNTE_DATEN: {json.dumps(accumulated, ensure_ascii=False)}]"

        try:
            result = extract_lead(augmented, history=history)

            # Merge non-null fields
            new_fields = {k: v for k, v in result.data.model_dump().items() if v is not None}
            accumulated = {**accumulated, **new_fields}

            print(f"MELANIE: {result.reply}")
            print(
                f"[Status={result.data.Status} | "
                f"Menge={accumulated.get('Menge')} | "
                f"Typ={accumulated.get('Kundentyp')} | "
                f"Distanz={accumulated.get('Distanz_km')} km | "
                f"Email={accumulated.get('E_Mail')} | "
                f"Rechnung={accumulated.get('Rechnung_gewuenscht')}]"
            )
            history += [
                {"role": "user",      "content": user_msg},
                {"role": "assistant", "content": result.reply},
            ]
        except Exception as e:
            print(f"ERROR: {e}")
            break


# ── Scenarios ────────────────────────────────────────────────────────────────

run_scenario(
    "1 - Werkstatt Zone A, gute Menge (Koblenz, 200+ Reifen)",
    [
        with_distance(
            "Hallo wir sind eine Kfz-Werkstatt und haben regelmaessig alte Reifen. "
            "Koennt ihr die abholen? Wir sind in Koblenz",
            "Koblenz",
        ),
        "So 200 bis 250 Stueck PKW Reifen",
        "Nein die sind nicht auf Felgen. Wir haben eine Hebebuehne also kein Problem",
        "Thomas Bauer, Musterstrasse 12, 56068 Koblenz. t.bauer@werkstatt-koblenz.de",
    ],
)

run_scenario(
    "2 - Privatkunde Zone A, zu wenig fuer Abholung (Westerburg, 20 Reifen)",
    [
        with_distance(
            "Hallo ich habe zuhause noch 20 alte Autoreifen rumliegen",
            "Westerburg",
        ),
        "Ja einmalig, die stehen im Keller",
        "Ok ich bringe sie vorbei. Brauche ich einen Termin?",
    ],
)

run_scenario(
    "3 - Tankstelle Zone B, unter 200 Reifen - Upsell Versuch (Alzey)",
    [
        with_distance(
            "Moin wir haben eine Tankstelle und wollen ca 80 Reifen entsorgen. PLZ 55234",
            "Alzey",
        ),
        "Hmm ja vielleicht koennen wir noch ein paar mehr zusammenstellen. Was kostet das dann?",
        "Ok wir versuchen auf 200 zu kommen bis naechste Woche",
    ],
)

run_scenario(
    "4 - Muenchen, viel zu weit, kleine Menge (Rejection)",
    [
        with_distance(
            "Hi ich hab 60 gebrauchte PKW Reifen und bin in Muenchen",
            "Muenchen",
        ),
    ],
)

run_scenario(
    "5 - Werkstatt fragt nach Rechnung (Bonn, 300 Reifen)",
    [
        with_distance(
            "Guten Tag wir haben ca 300 PKW Reifen in Bonn zu entsorgen",
            "Bonn",
        ),
        "Ja wir sind eine Werkstatt, wir haben regelmaessig Reifen",
        "Gut. Und bekommen wir dafuer auch eine Rechnung oder einen Entsorgungsnachweis?",
        "Die Email ist buchhaltung@autohaus-bonn.de",
    ],
)

print(f"\n{SEP}")
print("ALLE SZENARIEN ABGESCHLOSSEN")
print(SEP)
