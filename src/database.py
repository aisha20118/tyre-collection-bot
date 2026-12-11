import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "appointments.db"

# Columns added after initial release — auto-migrated in init_db()
_MIGRATIONS = [
    ("lat",        "REAL"),
    ("lon",        "REAL"),
    ("distanz_km", "REAL"),
    ("kundentyp",  "TEXT"),
]


def init_db() -> None:
    DB_PATH.parent.mkdir(exist_ok=True)
    with _conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS appointments (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id          INTEGER NOT NULL,
                kundenname       TEXT,
                email            TEXT,
                telefonnummer    TEXT,
                adresse          TEXT,
                menge            INTEGER NOT NULL DEFAULT 0,
                reifenart        TEXT,
                fahrzeugtyp      TEXT,
                ladehilfe        INTEGER,
                anlieferung      INTEGER,
                gesamtpreis      REAL,
                lat              REAL,
                lon              REAL,
                distanz_km       REAL,
                kundentyp        TEXT,
                slot_date        TEXT NOT NULL,
                slot_time        TEXT NOT NULL,
                status           TEXT NOT NULL DEFAULT 'BOOKED',
                created_at       TEXT DEFAULT (datetime('now'))
            )
        """)
        # Auto-migrate: add new columns to existing tables without data loss
        for col, typedef in _MIGRATIONS:
            try:
                conn.execute(f"ALTER TABLE appointments ADD COLUMN {col} {typedef}")
            except sqlite3.OperationalError:
                pass  # column already exists — safe to ignore
        conn.commit()


@contextmanager
def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def insert_appointment(row: dict) -> int:
    with _conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO appointments
                (chat_id, kundenname, email, telefonnummer, adresse, menge,
                 reifenart, fahrzeugtyp, ladehilfe, anlieferung, gesamtpreis,
                 lat, lon, distanz_km, kundentyp, slot_date, slot_time)
            VALUES
                (:chat_id, :kundenname, :email, :telefonnummer, :adresse, :menge,
                 :reifenart, :fahrzeugtyp, :ladehilfe, :anlieferung, :gesamtpreis,
                 :lat, :lon, :distanz_km, :kundentyp, :slot_date, :slot_time)
            """,
            row,
        )
        conn.commit()
        return cur.lastrowid


def booked_tyres_for_slot(slot_date: str, slot_time: str) -> int:
    """Total tyres already booked in a given slot."""
    with _conn() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(menge), 0) FROM appointments "
            "WHERE slot_date = ? AND slot_time = ? AND status = 'BOOKED'",
            (slot_date, slot_time),
        ).fetchone()
        return int(row[0])


def booked_rounds_for_day(slot_date: str) -> int:
    """Number of distinct time-slots (rounds) already booked on a given day."""
    with _conn() as conn:
        row = conn.execute(
            "SELECT COUNT(DISTINCT slot_time) FROM appointments "
            "WHERE slot_date = ? AND status = 'BOOKED'",
            (slot_date,),
        ).fetchone()
        return int(row[0])


def get_appointments_for_date(date: str) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM appointments WHERE slot_date = ? AND status = 'BOOKED' "
            "ORDER BY slot_time",
            (date,),
        ).fetchall()
        return [dict(r) for r in rows]
