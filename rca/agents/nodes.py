"""
LangGraph node functions for the RCA agent graph.

Graph topology:
  START → prepare → [approval_agent ‖ dau_agent ‖ traffic_agent ‖ holiday_agent] → synthesize → END
"""
from __future__ import annotations

import pandas as pd

from rca.data_loader import get_rows
from rca.holiday_checker import check_holidays
from rca.analysers import analyse_approval, analyse_dau, analyse_traffic, get_top_drops, get_top_rises
import rca.llm_client as llm
from rca.agents.state import RCAState


# ---------------------------------------------------------------------------
# Serialization helpers (DataFrame ↔ plain dicts for state transport)
# ---------------------------------------------------------------------------

def _serialize_row(row: pd.Series) -> dict:
    out = {}
    for k, v in row.items():
        key = str(k)
        if hasattr(v, "isoformat"):
            out[key] = v.isoformat()
        else:
            try:
                out[key] = None if pd.isna(v) else v
            except (TypeError, ValueError):
                out[key] = v
    return out


def _serialize_df(df: pd.DataFrame) -> list:
    return [_serialize_row(row) for _, row in df.iterrows()]


def _deserialize_row(d: dict) -> pd.Series:
    if "Date" in d:
        d = dict(d)
        d["Date"] = pd.to_datetime(d["Date"])
    return pd.Series(d)


def _deserialize_df(records: list) -> pd.DataFrame:
    df = pd.DataFrame(records)
    if "Date" in df.columns:
        df["Date"] = pd.to_datetime(df["Date"])
    return df


def _holiday_ctx(info: dict) -> str:
    if not info:
        return ""
    if info.get("is_holiday"):
        return f"Holiday context: Target date is {info['holiday_name']}."
    parts = []
    for h in info.get("nearby", []):
        direction = "before" if h["days_away"] < 0 else "after"
        parts.append(f"{h['name']} was {abs(h['days_away'])} day(s) {direction}")
    if info.get("manual_note"):
        parts.append(f"User note: {info['manual_note']}")
    return ("Holiday context: " + "; ".join(parts) + ".") if parts else ""


# ---------------------------------------------------------------------------
# Node: prepare
# Loads data from xlsx and serialises into state for parallel agents
# ---------------------------------------------------------------------------

def prepare_node(state: RCAState) -> dict:
    target_row, comp_df = get_rows(
        state["target_date"],
        state["n_days"],
        state.get("manual_comp_dates") or [],
        dow_normalize=state.get("dow_normalize", False),
        last_week=state.get("last_week", False),
    )
    hinfo = check_holidays(state["target_date"], state.get("holiday_note", ""))
    return {
        "target_row_dict": _serialize_row(target_row),
        "comp_records": _serialize_df(comp_df),
        "day_of_week": str(target_row.get("DAY", "")),
        "comp_start": comp_df["Date"].min().strftime("%d %b %Y"),
        "comp_end": comp_df["Date"].max().strftime("%d %b %Y"),
        "holiday_result": hinfo,
        "holiday_ctx_str": _holiday_ctx(hinfo),
    }


# ---------------------------------------------------------------------------
# Node: approval_agent
# ---------------------------------------------------------------------------

def approval_agent_node(state: RCAState) -> dict:
    target_row = _deserialize_row(state["target_row_dict"])
    comp_df = _deserialize_df(state["comp_records"])

    result = analyse_approval(target_row, comp_df)
    narrative = llm.approval_narrative(
        state["target_date"], state["n_days"], result, state.get("holiday_ctx_str", ""),
        day_of_week=state.get("day_of_week", ""),
        comp_start=state.get("comp_start", ""),
        comp_end=state.get("comp_end", ""),
    )
    return {"approval_result": result, "approval_narrative": narrative}


# ---------------------------------------------------------------------------
# Node: dau_agent
# ---------------------------------------------------------------------------

def dau_agent_node(state: RCAState) -> dict:
    target_row = _deserialize_row(state["target_row_dict"])
    comp_df = _deserialize_df(state["comp_records"])

    result = analyse_dau(target_row, comp_df)
    narrative = llm.dau_narrative(
        state["target_date"], state["n_days"], result, state.get("holiday_ctx_str", ""),
        day_of_week=state.get("day_of_week", ""),
        comp_start=state.get("comp_start", ""),
        comp_end=state.get("comp_end", ""),
    )
    return {"dau_result": result, "dau_narrative": narrative}


# ---------------------------------------------------------------------------
# Node: traffic_agent
# ---------------------------------------------------------------------------

def traffic_agent_node(state: RCAState) -> dict:
    target_row = _deserialize_row(state["target_row_dict"])
    comp_df = _deserialize_df(state["comp_records"])

    result = analyse_traffic(target_row, comp_df)
    narrative = llm.traffic_narrative(
        state["target_date"], state["n_days"], result, state.get("holiday_ctx_str", ""),
        day_of_week=state.get("day_of_week", ""),
        comp_start=state.get("comp_start", ""),
        comp_end=state.get("comp_end", ""),
    )
    return {"traffic_result": result, "traffic_narrative": narrative}


# ---------------------------------------------------------------------------
# Node: holiday_agent
# ---------------------------------------------------------------------------

def holiday_agent_node(state: RCAState) -> dict:
    info = state.get("holiday_result") or {}
    narrative = llm.holiday_narrative(
        state["target_date"],
        state.get("day_of_week", ""),
        info,
    )
    return {"holiday_narrative": narrative}


# ---------------------------------------------------------------------------
# Node: synthesize
# Merges all 4 agent outputs into ranked root causes + executive summary
# ---------------------------------------------------------------------------

def synthesize_node(state: RCAState) -> dict:
    sections = [
        state.get("approval_result") or {},
        state.get("dau_result") or {},
        state.get("traffic_result") or {},
    ]
    top_drops = get_top_drops(sections)
    top_rises = get_top_rises(sections)

    final_text = llm.final_summary(
        state["target_date"],
        state["n_days"],
        state.get("approval_narrative", ""),
        state.get("dau_narrative", ""),
        state.get("traffic_narrative", ""),
        state.get("holiday_narrative", ""),
        state.get("holiday_result") or {},
        top_drops,
        top_rises,
    )

    parsed = llm.parse_final(final_text)
    return {
        "ranked_causes": parsed["ranked_causes"],
        "executive_summary": parsed["executive_summary"],
        "key_metrics": parsed["key_metrics"],
        "top_drops": top_drops,
        "top_rises": top_rises,
    }
