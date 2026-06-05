from __future__ import annotations

import threading
from rca.agents.graph import build_graph
from rca.llm_client import reset_traces, get_traces

# ---------------------------------------------------------------------------
# Result cache: FIFO in-memory, max 20 entries
# ---------------------------------------------------------------------------

_rca_cache: dict = {}
_rca_cache_order: list = []
_RCA_CACHE_MAX = 20
_cache_lock = threading.Lock()


def clear_rca_cache() -> None:
    with _cache_lock:
        _rca_cache.clear()
        _rca_cache_order.clear()


def _is_failed_run(result: dict) -> bool:
    return any(t.get("error") for t in result.get("traces", []))


def run_rca(
    target_date: str,
    n_days: int,
    holiday_note: str = "",
    manual_comp_dates: list[str] | None = None,
    dow_normalize: bool = False,
    last_week: bool = False,
) -> dict:
    n_days = max(1, min(15, int(n_days)))
    cache_key = (
        target_date,
        n_days,
        holiday_note.strip(),
        frozenset(manual_comp_dates or []),
        dow_normalize,
        last_week,
    )

    with _cache_lock:
        if cache_key in _rca_cache:
            return _rca_cache[cache_key]

    reset_traces()
    graph = build_graph()
    state = graph.invoke({
        "target_date": target_date,
        "n_days": n_days,
        "holiday_note": holiday_note.strip(),
        "manual_comp_dates": manual_comp_dates or [],
        "dow_normalize": dow_normalize,
        "last_week": last_week,
    })

    approval = state.get("approval_result") or {}
    approval["narrative"] = state.get("approval_narrative", "")

    dau = state.get("dau_result") or {}
    dau["narrative"] = state.get("dau_narrative", "")

    traffic = state.get("traffic_result") or {}
    traffic["narrative"] = state.get("traffic_narrative", "")

    result = {
        "target_date": target_date,
        "day_of_week": state.get("day_of_week", ""),
        "n_days": n_days,
        "comp_start": state.get("comp_start", ""),
        "comp_end": state.get("comp_end", ""),
        "holiday_info": state.get("holiday_result") or {},
        "holiday_narrative": state.get("holiday_narrative", ""),
        "approval": approval,
        "dau": dau,
        "traffic": traffic,
        "final": {
            "ranked_causes": state.get("ranked_causes") or [],
            "executive_summary": state.get("executive_summary", ""),
            "key_metrics": state.get("key_metrics") or [],
            "top_rises": state.get("top_rises") or [],
        },
        "top_drops": state.get("top_drops") or [],
        "top_rises": state.get("top_rises") or [],
        "traces": get_traces(),
    }

    if not _is_failed_run(result):
        with _cache_lock:
            if len(_rca_cache_order) >= _RCA_CACHE_MAX:
                evict = _rca_cache_order.pop(0)
                _rca_cache.pop(evict, None)
            _rca_cache[cache_key] = result
            _rca_cache_order.append(cache_key)

    return result
