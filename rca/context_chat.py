from __future__ import annotations

from rca.llm_client import call_llm


def _build_context(result: dict) -> str:
    final = result.get("final", {})
    causes = final.get("ranked_causes", [])
    causes_text = "\n".join(
        f"  {i+1}. {c['cause']} — {c.get('impact', '')} | evidence: {c.get('evidence', '')}"
        for i, c in enumerate(causes[:5])
    ) or "  None identified."
    key_metrics = ", ".join(final.get("key_metrics", [])[:8]) or "None."
    return "\n".join([
        f"RCA Analysis for {result.get('target_date')} ({result.get('day_of_week', '')})",
        f"Comparison window: last {result.get('n_days')} days"
        f" ({result.get('comp_start')} to {result.get('comp_end')})",
        "",
        f"Executive Summary: {final.get('executive_summary', 'N/A')}",
        "",
        f"Ranked Root Causes:\n{causes_text}",
        "",
        f"Key Metrics to Monitor: {key_metrics}",
        "",
        f"Approval: {result.get('approval', {}).get('narrative', 'N/A')}",
        f"DAU: {result.get('dau', {}).get('narrative', 'N/A')}",
        f"Traffic: {result.get('traffic', {}).get('narrative', 'N/A')}",
        f"Holiday: {result.get('holiday_narrative', 'N/A')}",
    ])


def answer_question(message: str, result: dict) -> str:
    context = _build_context(result)
    system = (
        "You are an RCA analyst for BuyLeads (IndiaMart B2B marketplace). "
        "Answer the user's question based only on the following analysis context. "
        "Be concise and specific. Use bullet points for lists. "
        "If the question cannot be answered from this context, say so clearly.\n\n"
        + context
    )
    return call_llm(system, message, agent="context_chat", max_tokens=500)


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
