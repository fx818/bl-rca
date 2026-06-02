from __future__ import annotations

import json
import os
import re
import time
from threading import Lock
from dotenv import load_dotenv
from openai import OpenAI

from rca.prompt_loader import render

load_dotenv()

_traces: list[dict] = []
_traces_lock = Lock()


def reset_traces() -> None:
    global _traces
    with _traces_lock:
        _traces = []


def get_traces() -> list[dict]:
    with _traces_lock:
        return list(_traces)


def _client() -> OpenAI:
    return OpenAI(
        base_url=os.getenv("LLM_BASE_URL"),
        api_key=os.getenv("LLM_API_KEY"),
    )


def call_llm(system_prompt: str, user_message: str, agent: str, max_tokens: int = 600) -> str:
    start = time.monotonic()
    response_text = ""
    error = None
    input_tokens = output_tokens = 0
    try:
        client = _client()
        resp = client.chat.completions.create(
            model=os.getenv("LLM_MODEL", "gpt-4o"),
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            temperature=0.3,
            max_tokens=max_tokens,
        )
        response_text = resp.choices[0].message.content.strip()
        if resp.usage:
            input_tokens = resp.usage.prompt_tokens
            output_tokens = resp.usage.completion_tokens
    except Exception as e:
        response_text = f"[LLM unavailable: {e}]"
        error = str(e)
    finally:
        elapsed = round(time.monotonic() - start, 2)
        with _traces_lock:
            _traces.append({
                "agent": agent,
                "system_prompt": system_prompt,
                "user_prompt": user_message,
                "response": response_text,
                "elapsed_s": elapsed,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "error": error,
            })
    return response_text


# ---------------------------------------------------------------------------
# Metric formatters
# ---------------------------------------------------------------------------

def _fmt_metrics(metrics: list[dict]) -> str:
    lines = []
    for m in metrics:
        sign = "▼" if m["dropped"] else "▲"
        pct = f"{m['pct_change']:+.1f}%"
        val = f"{m['target_value']:,.0f}"
        avg = f"{m['avg_value']:,.0f}"
        lines.append(f"  {sign} {m['name']}: {val} vs avg {avg} ({pct})")
    return "\n".join(lines) if lines else "  No data."


def _fmt_groups(groups: dict) -> str:
    parts = []
    for group, items in groups.items():
        parts.append(f"[{group}]")
        parts.append(_fmt_metrics(items))
    return "\n".join(parts)


def _fmt_drops(top_drops: list[dict]) -> str:
    return "\n".join(
        f"  • {m['name']}: {m['pct_change']:+.1f}%"
        f" (target {m['target_value']:,.0f} vs avg {m['avg_value']:,.0f})"
        for m in top_drops[:8]
    ) or "  No significant drops detected."


def _fmt_rises(top_rises: list[dict]) -> str:
    return "\n".join(
        f"  • {m['name']}: {m['pct_change']:+.1f}%"
        f" (target {m['target_value']:,.0f} vs avg {m['avg_value']:,.0f})"
        for m in top_rises[:8]
    ) or "  No significant rises detected."


# ---------------------------------------------------------------------------
# Agent narrative functions — each reads from prompts/<agent>.md
# ---------------------------------------------------------------------------

def approval_narrative(
    target_date: str, n_days: int, section: dict, holiday_ctx: str,
    day_of_week: str = "", comp_start: str = "", comp_end: str = "",
) -> str:
    data = _fmt_metrics(section["metrics"])
    system_prompt = render(
        "approval_agent",
        target_date=target_date,
        day_of_week=day_of_week or "—",
        n_days=n_days,
        comp_start=comp_start or "—",
        comp_end=comp_end or "—",
        metrics=data,
        holiday_context=holiday_ctx or "No holiday or event context detected.",
    )
    user_message = f"Approval funnel metrics:\n{data}\n\nAnalyze the above and provide your findings."
    return call_llm(system_prompt, user_message, agent="approval_agent", max_tokens=600)


def dau_narrative(
    target_date: str, n_days: int, section: dict, holiday_ctx: str,
    day_of_week: str = "", comp_start: str = "", comp_end: str = "",
) -> str:
    data = _fmt_groups(section["groups"])
    system_prompt = render(
        "dau_agent",
        target_date=target_date,
        day_of_week=day_of_week or "—",
        n_days=n_days,
        comp_start=comp_start or "—",
        comp_end=comp_end or "—",
        metrics=data,
        holiday_context=holiday_ctx or "No holiday or event context detected.",
    )
    user_message = f"DAU metrics:\n{data}\n\nAnalyze the above and provide your findings."
    return call_llm(system_prompt, user_message, agent="dau_agent", max_tokens=700)


def traffic_narrative(
    target_date: str, n_days: int, section: dict, holiday_ctx: str,
    day_of_week: str = "", comp_start: str = "", comp_end: str = "",
) -> str:
    data = _fmt_groups(section["groups"])
    system_prompt = render(
        "traffic_agent",
        target_date=target_date,
        day_of_week=day_of_week or "—",
        n_days=n_days,
        comp_start=comp_start or "—",
        comp_end=comp_end or "—",
        metrics=data,
        holiday_context=holiday_ctx or "No holiday or event context detected.",
    )
    user_message = f"Traffic metrics:\n{data}\n\nAnalyze the above and provide your findings."
    return call_llm(system_prompt, user_message, agent="traffic_agent", max_tokens=700)


def holiday_narrative(
    target_date: str, day_of_week: str, holiday_info: dict,
) -> str:
    nearby_text = (
        "; ".join(
            f"{h['name']} on {h['date']} ({abs(h['days_away'])}d {'before' if h['days_away'] < 0 else 'after'})"
            for h in holiday_info.get("nearby", [])
        ) or "None"
    )
    system_prompt = render(
        "holiday_agent",
        target_date=target_date,
        day_of_week=day_of_week or "—",
        is_holiday="Yes" if holiday_info.get("is_holiday") else "No",
        holiday_name=holiday_info.get("holiday_name") or "N/A",
        nearby_holidays=nearby_text,
        manual_note=holiday_info.get("manual_note") or "None provided.",
    )
    user_message = f"Assess the holiday/event impact for {target_date} ({day_of_week or '—'})."
    return call_llm(system_prompt, user_message, agent="holiday_agent", max_tokens=400)


def final_summary(
    target_date: str,
    n_days: int,
    approval_text: str,
    dau_text: str,
    traffic_text: str,
    holiday_text: str,
    holiday_info: dict,
    top_drops: list[dict],
    top_rises: list[dict] | None = None,
) -> str:
    drops_text = _fmt_drops(top_drops)
    rises_text = _fmt_rises(top_rises or [])
    system_prompt = render(
        "synthesizer",
        target_date=target_date,
        n_days=n_days,
        approval_findings=approval_text or "No findings.",
        dau_findings=dau_text or "No findings.",
        traffic_findings=traffic_text or "No findings.",
        holiday_findings=holiday_text or "No findings.",
        top_drops=drops_text,
        top_rises=rises_text,
    )
    user_message = (
        f"Top metric drops:\n{drops_text}\n\n"
        f"Notable metric rises:\n{rises_text}\n\n"
        "Synthesize the agent findings into a ranked root cause analysis."
    )
    return call_llm(system_prompt, user_message, agent="synthesizer", max_tokens=1200)


# ---------------------------------------------------------------------------
# Parse structured LLM output from synthesizer
# ---------------------------------------------------------------------------

def _ensure_cause_keys(causes: list[dict]) -> list[dict]:
    for c in causes:
        c.setdefault("cause", "")
        c.setdefault("impact", "")
        c.setdefault("evidence", "")
        c.setdefault("confidence", None)
    return causes


def parse_final(text: str) -> dict:
    # Path 1: fenced JSON block
    m = re.search(r"```json\s*(\{.*?\})\s*```", text, re.DOTALL)
    if m:
        try:
            data = json.loads(m.group(1))
            causes = _ensure_cause_keys(data.get("ranked_causes") or [])
            return {
                "ranked_causes": causes,
                "executive_summary": data.get("executive_summary", "").strip(),
                "key_metrics": data.get("key_metrics") or [],
                "raw": text,
            }
        except (json.JSONDecodeError, KeyError, TypeError):
            pass

    # Path 2: line-scanner fallback
    causes, key_metrics = [], []
    exec_summary = ""
    mode = None
    for line in text.splitlines():
        s = line.strip()
        # Strip markdown bold markers
        s_clean = s.lstrip("*#").rstrip("*").strip()
        if re.match(r"ROOT CAUSES", s_clean, re.IGNORECASE):
            mode = "causes"
            continue
        if re.match(r"EXECUTIVE SUMMARY", s_clean, re.IGNORECASE):
            mode = "exec"
            continue
        if re.match(r"KEY METRICS", s_clean, re.IGNORECASE):
            mode = "metrics"
            continue
        if mode == "causes" and s and s[0].isdigit():
            parts = s.split("|")
            confidence = None
            conf_raw = next((p for p in parts if "confidence" in p.lower()), None)
            if conf_raw:
                cm = re.search(r"(\d+)", conf_raw)
                confidence = int(cm.group(1)) if cm else None
            causes.append({
                "cause": parts[0].lstrip("0123456789. ").strip(),
                "impact": parts[1].replace("Impact:", "").strip() if len(parts) > 1 else "",
                "evidence": parts[2].replace("Evidence:", "").strip() if len(parts) > 2 else "",
                "confidence": confidence,
            })
        elif mode == "exec" and s:
            exec_summary += (" " if exec_summary else "") + s
        elif mode == "metrics" and s.startswith("-"):
            key_metrics.append(s.lstrip("- ").strip())

    return {
        "ranked_causes": causes,
        "executive_summary": exec_summary.strip(),
        "key_metrics": key_metrics,
        "raw": text,
    }
