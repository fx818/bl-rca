from __future__ import annotations

import json
import re

from rca.llm_client import call_llm


def parse_chat_input(message: str, today: str, reference_date: str | None = None) -> dict:
    """Parse natural language message into run_rca parameters.

    reference_date: the analysis date already on screen (e.g. '2025-06-17').
    Relative phrases like 'last Tuesday' or 'same day last week' are resolved
    relative to reference_date when provided, otherwise relative to today.
    """
    anchor = reference_date or today
    anchor_note = (
        f"The user is currently viewing an analysis for {anchor}. "
        "Resolve ALL relative date references ('last Tuesday', 'last week', "
        "'same day last week', 'previous week', 'a week before this', etc.) "
        f"relative to {anchor}, NOT relative to today ({today})."
        if reference_date and reference_date != today
        else ""
    )
    system_prompt = (
        f"Today is {today}. {anchor_note}\n"
        "Extract RCA analysis parameters from the user message.\n"
        "Return ONLY a JSON object, no markdown fences, no explanation.\n\n"
        "If the message contains a date or time reference (specific date, 'yesterday', 'last week', "
        "'last Monday', a month name, 'same day last week', 'compare with', etc.), return:\n"
        '{"target_date": "YYYY-MM-DD", "n_days": 1, "manual_comp_dates": [], "holiday_note": ""}\n\n'
        "If the message mentions TWO specific dates (e.g. 'compare June 11 with June 18', "
        "'compare X and Y', 'X vs Y'), the EARLIER date is target_date and the LATER date goes "
        "in manual_comp_dates as a list with one element. Set n_days to 1.\n\n"
        "If the message contains NO date or time reference at all (e.g. a pure question about metrics, "
        "a request for explanation, general analysis chat), return:\n"
        '{"no_date": true}\n\n'
        "Rules for date extraction:\n"
        "- target_date: the primary/earlier date to analyse (YYYY-MM-DD)\n"
        "- n_days: comparison window in days (default 1, max 15; use 7 for 'last week')\n"
        "- manual_comp_dates: list of explicit comparison dates (YYYY-MM-DD); empty list if not applicable\n"
        "- holiday_note: any event context mentioned, else empty string\n"
        f"- Resolve relative dates from the anchor date ({anchor}), not from today"
    )
    raw = call_llm(system_prompt, message, agent="chat_parser", max_tokens=80)
    match = re.search(r"\{[^}]+\}", raw, re.DOTALL)
    if not match:
        raise ValueError(f"Could not understand date from: {message!r}")
    try:
        data = json.loads(match.group(0))
        if data.get("no_date"):
            raise ValueError(f"No date reference in: {message!r}")
        target_date = str(data.get("target_date", "")).strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", target_date):
            raise ValueError
        raw_comp = data.get("manual_comp_dates") or []
        manual_comp = [
            d for d in (str(x).strip() for x in raw_comp)
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d)
        ]
        return {
            "target_date": target_date,
            "n_days": max(1, min(15, int(data.get("n_days", 1)))),
            "manual_comp_dates": manual_comp,
            "holiday_note": str(data.get("holiday_note", "")),
        }
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        raise ValueError(f"Could not understand date from: {message!r}")
