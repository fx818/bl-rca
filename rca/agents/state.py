from typing import Any, TypedDict


class RCAState(TypedDict, total=False):
    # ---- Input ----
    target_date: str
    n_days: int
    holiday_note: str
    manual_comp_dates: list[str]

    # ---- Prepared (from prepare node) ----
    target_row_dict: dict[str, Any]
    comp_records: list[dict[str, Any]]
    day_of_week: str
    comp_start: str
    comp_end: str
    holiday_result: dict
    holiday_ctx_str: str
    dow_normalize: bool
    last_week: bool

    # ---- Agent results (parallel nodes) ----
    approval_result: dict
    approval_narrative: str

    dau_result: dict
    dau_narrative: str

    traffic_result: dict
    traffic_narrative: str

    holiday_narrative: str

    # ---- Final synthesis ----
    ranked_causes: list
    executive_summary: str
    key_metrics: list
    top_drops: list
    top_rises: list
