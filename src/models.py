from pydantic import BaseModel, field_validator
from typing import Optional, Literal, Any


class LeadData(BaseModel):
    Kundenname: Optional[str] = None
    E_Mail: Optional[str] = None
    Telefonnummer: Optional[str] = None
    Adresse: Optional[str] = None
    Menge: Optional[int] = None
    Reifenart: Optional[str] = None
    Termin: Optional[str] = None
    Ladehilfe_vorhanden: Optional[bool] = None
    Anlieferung: Optional[bool] = None
    Kundentyp: Optional[Literal["Werkstatt", "Privatkunde"]] = None
    Fahrzeugtyp: Optional[str] = None
    Gesamtpreis: Optional[float] = None
    Distanz_km: Optional[float] = None
    Innerhalb_Radius: Optional[bool] = None
    Rechnung_gewuenscht: Optional[bool] = None
    Status: Optional[Literal["PENDING", "COMPLETE", "MANUAL_REVIEW", "REJECTED"]] = "PENDING"

    @field_validator("Kundentyp", mode="before")
    @classmethod
    def coerce_kundentyp(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        s = str(v).lower()
        if any(w in s for w in ("werkstatt", "tankstelle", "betrieb", "firma", "regelm")):
            return "Werkstatt"
        if any(w in s for w in ("privat", "einmalig", "privatkunde")):
            return "Privatkunde"
        return None  # unknown value → null rather than crash

    @field_validator("Gesamtpreis", mode="before")
    @classmethod
    def coerce_gesamtpreis(cls, v: Any) -> Optional[float]:
        if v is None:
            return None
        try:
            return float(v)
        except (ValueError, TypeError):
            return None

    @field_validator("Menge", mode="before")
    @classmethod
    def coerce_menge(cls, v: Any) -> Optional[int]:
        if v is None:
            return None
        try:
            return int(v)
        except (ValueError, TypeError):
            return None


class BotResponse(BaseModel):
    reply: str
    data: LeadData
    raw_message: str
