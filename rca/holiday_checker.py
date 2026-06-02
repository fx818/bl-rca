from datetime import date, timedelta
from typing import Optional

INDIAN_HOLIDAYS: dict[str, str] = {
    "2025-01-26": "Republic Day",
    "2025-03-14": "Holi",
    "2025-03-31": "Id-ul-Fitr (Eid)",
    "2025-04-10": "Ram Navami",
    "2025-04-14": "Dr. Ambedkar Jayanti / Baisakhi",
    "2025-04-18": "Good Friday",
    "2025-05-12": "Buddha Purnima",
    "2025-06-07": "Id-ul-Adha (Bakrid)",
    "2025-07-06": "Muharram",
    "2025-08-15": "Independence Day",
    "2025-08-16": "Janmashtami",
    "2025-09-05": "Milad-un-Nabi (Eid-e-Milad)",
    "2025-10-02": "Gandhi Jayanti / Dussehra",
    "2025-10-20": "Diwali (Lakshmi Puja)",
    "2025-10-21": "Govardhan Puja",
    "2025-10-22": "Bhai Dooj",
    "2025-11-05": "Guru Nanak Jayanti",
    "2025-11-15": "Guru Tegh Bahadur Martyrdom Day",
    "2025-12-25": "Christmas",
    "2026-01-26": "Republic Day",
    "2026-03-03": "Holi",
    "2026-03-20": "Id-ul-Fitr (Eid)",
    "2026-03-29": "Ram Navami",
    "2026-04-03": "Good Friday",
    "2026-04-14": "Dr. Ambedkar Jayanti / Baisakhi",
    "2026-05-01": "Labour Day / Maharashtra Day",
    "2026-05-31": "Buddha Purnima",
    "2026-08-15": "Independence Day",
    "2026-09-04": "Janmashtami",
    "2026-10-02": "Gandhi Jayanti",
    "2026-10-19": "Dussehra",
    "2026-11-08": "Diwali",
    "2026-11-09": "Govardhan Puja",
    "2026-11-24": "Guru Nanak Jayanti",
    "2026-12-25": "Christmas",
}

LOOKAHEAD_DAYS = 3


def check_holidays(target_date_str: str, manual_note: str = "") -> dict:
    try:
        target = date.fromisoformat(target_date_str)
    except ValueError:
        return {"is_holiday": False, "holiday_name": None, "nearby": [], "manual_note": manual_note}

    holiday_name: Optional[str] = INDIAN_HOLIDAYS.get(target_date_str)
    is_holiday = holiday_name is not None

    nearby = []
    for delta in range(-LOOKAHEAD_DAYS, LOOKAHEAD_DAYS + 1):
        if delta == 0:
            continue
        d = target + timedelta(days=delta)
        d_str = d.isoformat()
        name = INDIAN_HOLIDAYS.get(d_str)
        if name:
            nearby.append({"date": d_str, "name": name, "days_away": delta})

    return {
        "is_holiday": is_holiday,
        "holiday_name": holiday_name,
        "nearby": nearby,
        "manual_note": manual_note.strip(),
    }
