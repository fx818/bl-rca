from __future__ import annotations

import json
import math
import threading
from datetime import datetime
from pathlib import Path

import numpy as np

RUNS_FILE = Path(__file__).resolve().parent.parent / "runs.json"
_lock = threading.Lock()


# ---------------------------------------------------------------------------
# JSON serialisation helpers
# ---------------------------------------------------------------------------

class _Encoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            v = float(obj)
            return None if (math.isnan(v) or math.isinf(v)) else v
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if hasattr(obj, "isoformat"):
            return obj.isoformat()
        return super().default(obj)


def _sanitize(obj):
    """Recursively replace non-JSON-safe floats (nan/inf) with None."""
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    return obj


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def load_runs(limit: int | None = None) -> dict[str, dict]:
    """Return {run_id: result} for all (or most recent `limit`) saved runs."""
    if not RUNS_FILE.exists():
        return {}
    try:
        with open(RUNS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        entries = list(data.get("runs", {}).values())
        # Sort by saved_at descending so most recent are loaded first
        entries.sort(key=lambda e: e.get("saved_at", ""), reverse=True)
        if limit:
            entries = entries[:limit]
        return {e["run_id"]: e["result"] for e in entries}
    except Exception:
        return {}


def save_run(run_id: str, result: dict) -> None:
    """Persist a single run to runs.json (append/overwrite by run_id)."""
    with _lock:
        data: dict = {"runs": {}}
        if RUNS_FILE.exists():
            try:
                with open(RUNS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if "runs" not in data:
                    data["runs"] = {}
            except Exception:
                data = {"runs": {}}

        data["runs"][run_id] = {
            "run_id": run_id,
            "saved_at": datetime.now().isoformat(),
            "result": _sanitize(result),
        }

        with open(RUNS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, cls=_Encoder, ensure_ascii=False, indent=2)


def delete_run(run_id: str) -> bool:
    """Remove a run by run_id. Returns True if deleted, False if not found."""
    with _lock:
        if not RUNS_FILE.exists():
            return False
        try:
            with open(RUNS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            runs = data.get("runs", {})
            if run_id not in runs:
                return False
            del runs[run_id]
            data["runs"] = runs
            with open(RUNS_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, cls=_Encoder, ensure_ascii=False, indent=2)
            return True
        except Exception:
            return False


def list_runs(limit: int = 100) -> list[dict]:
    """Return lightweight metadata for recent runs (no full result payload)."""
    if not RUNS_FILE.exists():
        return []
    try:
        with open(RUNS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        entries = list(data.get("runs", {}).values())
        entries.sort(key=lambda e: e.get("saved_at", ""), reverse=True)
        return [
            {
                "run_id": e["run_id"],
                "saved_at": e.get("saved_at", ""),
                "target_date": e["result"].get("target_date", ""),
                "day_of_week": e["result"].get("day_of_week", ""),
                "n_days": e["result"].get("n_days", ""),
                "executive_summary": (e["result"].get("final") or {}).get("executive_summary", "")[:120],
            }
            for e in entries[:limit]
        ]
    except Exception:
        return []
