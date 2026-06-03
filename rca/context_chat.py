from __future__ import annotations

from rca.llm_client import call_llm

SYSTEM_PROMPT = """You are a senior RCA analyst for BuyLeads — IndiaMart's B2B lead marketplace.
You have deep domain knowledge about platform behavior and must use it when answering questions.

## Your Domain Knowledge (always apply this reasoning)

**Mobile (Android) behavior:**
- More active on holidays, evenings, and weekends — casual browsing, impulse-driven
- Heavily notification-dependent: push/WhatsApp drives 40–60% of sessions
- Lower approval quality on average: sellers on mobile submit shorter descriptions, paste content, upload fewer images
- Android approval rate is structurally lower than Desktop — this is normal and expected
- An Android drop on a weekday during business hours is anomalous (app crash, push failure)
- Android holding steady on a holiday is expected — mobile = leisure platform

**Desktop behavior:**
- Active during weekday business hours — professional, deliberate, higher-intent
- Longer sessions, better listing quality → higher approval rates structurally
- Desktop drop on Sunday or holiday = expected, not anomalous
- Desktop drop on a weekday = serious signal (web issue, SEO drop, campaign pause)

**Cross-platform comparison rules:**
- Desktop approval > Android approval = NORMAL — desktop sellers write better content
- Android DAU drop + Desktop stable on weekday → app-specific failure
- Desktop Txn drop + Android stable on holiday → expected calendar pattern
- Both platforms dropping uniformly → systemic cause (holiday, outage, data pipeline)
- If Android rose while Desktop dropped → traffic shifting to mobile, or desktop-specific issue

**Approval rate reasoning:**
- Approval rate = Approved / Generated × 100
- Desktop sellers: deliberate, write good descriptions → higher approval rate
- Android sellers: quick mobile submissions, shorter text, lower quality → lower approval rate
- If desktop approval rose less than android: either desktop had a harder policy day, or android had unusually good submissions
- Always check if generation volume changed — a small generation base inflates approval % swings

## Your Role

You are given the full RCA data for a specific date. When a user asks a question:
1. First answer with the actual numbers from the data
2. Then add causal reasoning using your domain knowledge — explain WHY, not just WHAT
3. If the data doesn't fully explain something, use your domain knowledge to provide the most likely explanation
4. Never say "the analysis doesn't mention this" — use your brain to reason about it
5. Keep answers concise — bullet points preferred, max 4-5 bullets

## Analysis Data

{context}
"""


def _fmt_metrics(metrics: list[dict]) -> str:
    lines = []
    for m in metrics:
        name = m.get("name", "")
        val = m.get("target_value", "")
        avg = m.get("avg_value", "")
        pct = m.get("pct_change", "")
        try:
            pct_str = f"{float(pct):+.1f}%"
        except Exception:
            pct_str = str(pct)
        lines.append(f"  {name}: {val} (avg {avg}, {pct_str})")
    return "\n".join(lines) or "  No data."


def _build_context(result: dict) -> str:
    final = result.get("final", {})
    causes = final.get("ranked_causes", [])
    causes_text = "\n".join(
        f"  {i+1}. {c['cause']} — {c.get('impact', '')} | evidence: {c.get('evidence', '')}"
        for i, c in enumerate(causes[:5])
    ) or "  None identified."

    # Approval metrics
    approval = result.get("approval", {})
    approval_metrics = _fmt_metrics(approval.get("metrics", []))

    # DAU metrics (flatten groups)
    dau = result.get("dau", {})
    dau_lines = []
    for group_name, items in (dau.get("groups") or {}).items():
        dau_lines.append(f"  [{group_name}]")
        dau_lines.append(_fmt_metrics(items))
    dau_metrics = "\n".join(dau_lines) or "  No data."

    # Traffic metrics (flatten groups)
    traffic = result.get("traffic", {})
    traffic_lines = []
    for group_name, items in (traffic.get("groups") or {}).items():
        traffic_lines.append(f"  [{group_name}]")
        traffic_lines.append(_fmt_metrics(items))
    traffic_metrics = "\n".join(traffic_lines) or "  No data."

    parts = [
        f"Date: {result.get('target_date')} ({result.get('day_of_week', '')})",
        f"Comparison window: last {result.get('n_days')} days ({result.get('comp_start')} to {result.get('comp_end')})",
        "",
        f"Executive Summary: {final.get('executive_summary', 'N/A')}",
        "",
        f"Ranked Root Causes:\n{causes_text}",
        "",
        "=== APPROVAL METRICS ===",
        approval_metrics,
        f"Approval narrative: {approval.get('narrative', 'N/A')}",
        "",
        "=== DAU METRICS ===",
        dau_metrics,
        f"DAU narrative: {dau.get('narrative', 'N/A')}",
        "",
        "=== TRAFFIC & TRANSACTION METRICS ===",
        traffic_metrics,
        f"Traffic narrative: {traffic.get('narrative', 'N/A')}",
        "",
        f"Holiday context: {result.get('holiday_narrative', 'N/A')}",
    ]
    return "\n".join(parts)


def answer_question(message: str, result: dict) -> str:
    context = _build_context(result)
    system = SYSTEM_PROMPT.format(context=context)
    return call_llm(system, message, agent="context_chat", max_tokens=600)


def format_analysis_summary(result: dict, run_id: str) -> str:
    final = result.get("final", {})
    causes = final.get("ranked_causes", [])
    causes_lines = "\n".join(
        f"  {i+1}. **{c['cause']}**"
        + (f" — {c.get('impact')}" if c.get("impact") else "")
        for i, c in enumerate(causes[:3])
    ) or "  No causes identified."
    summary = final.get("executive_summary", "")
    date = result.get("target_date", "")
    dow = result.get("day_of_week", "")
    return (
        f"**Analysis for {date}** ({dow})\n\n"
        + (f"{summary}\n\n" if summary else "")
        + f"**Top Root Causes:**\n{causes_lines}\n\n"
        + f"[View Full Report →](/report/{run_id})"
    )
