from __future__ import annotations

import asyncio
import html as _html_mod
import logging
import math
import re
import uuid
from datetime import date
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.templating import Jinja2Templates
import uvicorn

from rca.engine import run_rca, clear_rca_cache
from rca.data_loader import reload_data, load_data
from rca.prompt_loader import (
    all_prompts, save_override, restore_default, reload_all,
    get_default_content, get_history, AGENT_NAMES,
)
from rca.persistence import load_runs, save_run, list_runs, delete_run

logger = logging.getLogger(__name__)

app = FastAPI(title="BuyLeads RCA Tool")
templates = Jinja2Templates(directory="templates")

# In-memory store — seeded from runs.json on startup, capped at _RUNS_MAX for RAM
_RUNS_MAX = 50
_recent_runs: dict[str, dict] = load_runs(limit=_RUNS_MAX)


# ---------------------------------------------------------------------------
# Jinja2 filters
# ---------------------------------------------------------------------------

def fmt_indian(value) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "—"
    try:
        v = float(value)
        if v >= 1e7:
            return f"{v / 1e7:.2f} Cr"
        if v >= 1e5:
            return f"{v / 1e5:.2f} L"
        if v >= 1e3:
            return f"{v / 1e3:.1f} K"
        return f"{v:.1f}"
    except Exception:
        return str(value)


def fmt_pct(value) -> str:
    try:
        return f"{float(value):+.1f}%"
    except Exception:
        return "—"


def pct_class(value) -> str:
    try:
        v = float(value)
        if v <= -10:
            return "drop-high"
        if v < 0:
            return "drop-low"
        if v >= 10:
            return "rise-high"
        return "rise-low"
    except Exception:
        return ""


def _inline_md(text: str) -> str:
    text = _html_mod.escape(text)
    text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text)
    return text


def render_bullets(text: str) -> str:
    """Convert LLM bullet output (•/-/*) to HTML <ul><li> elements."""
    if not text:
        return ""
    lines = text.split('\n')
    parts: list[str] = []
    in_list = False
    for line in lines:
        s = line.strip()
        if not s:
            if in_list:
                parts.append('</ul>')
                in_list = False
            continue
        is_bullet = bool(re.match(r'^[•\-\*–→][\s]', s)) or bool(re.match(r'^\d+\.\s', s))
        if is_bullet:
            if not in_list:
                parts.append('<ul class="narrative-list">')
                in_list = True
            content = re.sub(r'^[•\-\*–→\d\.]+\s*', '', s)
            parts.append(f'<li>{_inline_md(content)}</li>')
        else:
            if in_list:
                parts.append('</ul>')
                in_list = False
            parts.append(f'<p class="narrative-p">{_inline_md(s)}</p>')
    if in_list:
        parts.append('</ul>')
    return ''.join(parts)


def exec_bullets(text: str) -> str:
    """Render executive summary as bullets — forces prose into bullets if needed."""
    if not text:
        return ""
    has_bullets = bool(re.search(r'(?m)^[•\-\*–→]\s', text))
    if has_bullets:
        return render_bullets(text)
    # Prose fallback: split on ". " sentence boundaries → one bullet each
    sentences = re.split(r'(?<=[.!?])\s+', text.strip())
    sentences = [s.strip().rstrip('.') for s in sentences if s.strip()]
    items = ''.join(f'<li>{_inline_md(s)}</li>' for s in sentences)
    return f'<ul class="narrative-list">{items}</ul>'


templates.env.filters["fmt_indian"] = fmt_indian
templates.env.filters["fmt_pct"] = fmt_pct
templates.env.filters["pct_class"] = pct_class
templates.env.filters["render_bullets"] = render_bullets
templates.env.filters["exec_bullets"] = exec_bullets


# ---------------------------------------------------------------------------
# Page routes
# ---------------------------------------------------------------------------

@app.get("/prompts", response_class=HTMLResponse)
async def prompts_page(request: Request):
    return templates.TemplateResponse(request, "prompts.html")


@app.get("/history", response_class=HTMLResponse)
async def history_page(request: Request):
    return templates.TemplateResponse(request, "history.html")


@app.get("/report/{run_id}", response_class=HTMLResponse)
async def view_report(run_id: str, request: Request):
    result = _recent_runs.get(run_id) or load_runs().get(run_id)
    if not result:
        return HTMLResponse("<p style='font-family:sans-serif;padding:2rem'>Report not found. Please run a new analysis.</p>", status_code=404)
    return HTMLResponse(templates.env.get_template("report.html").render({**result, "run_id": run_id}))


@app.post("/api/chat-with-context")
async def chat_with_context(request: Request):
    body = await request.json()
    message = (body.get("message") or "").strip()
    run_id = (body.get("run_id") or "").strip()
    if not message:
        return JSONResponse({"error": "Message is empty."}, status_code=400)

    existing_result = _recent_runs.get(run_id)
    current_date = existing_result.get("target_date") if existing_result else None

    # Try to detect a new-analysis request by parsing a date
    try:
        from rca.chat_parser import parse_chat_input
        params = parse_chat_input(message, today=date.today().isoformat(), reference_date=current_date)
        manual_comp = params.get("manual_comp_dates") or []
        if params["target_date"] != current_date or manual_comp:
            result = await asyncio.to_thread(
                run_rca,
                params["target_date"],
                params["n_days"],
                params.get("holiday_note", ""),
                manual_comp or None,
            )
            new_run_id = str(uuid.uuid4())[:8]
            if len(_recent_runs) >= _RUNS_MAX:
                _recent_runs.pop(next(iter(_recent_runs)))
            _recent_runs[new_run_id] = result
            save_run(new_run_id, result)
            from rca.context_chat import format_analysis_summary
            summary = format_analysis_summary(result, new_run_id)
            return JSONResponse({"type": "analysis_summary", "text": summary, "run_id": new_run_id})
    except Exception:
        pass  # Not a date request — fall through to Q&A

    # Q&A against existing context
    if not existing_result:
        return JSONResponse({"error": "Analysis context expired. Please run a new analysis first."}, status_code=400)
    try:
        from rca.context_chat import answer_question
        answer = await asyncio.to_thread(answer_question, message, existing_result)
        return JSONResponse({"type": "answer", "text": answer})
    except Exception as e:
        logger.exception("Error in /api/chat-with-context")
        return JSONResponse({"error": "Could not process your question. Please try again."}, status_code=500)


@app.get("/chat", response_class=HTMLResponse)
async def chat_page(request: Request):
    return templates.TemplateResponse(request, "chat.html")


@app.post("/api/chat")
async def chat_analyse(request: Request):
    body = await request.json()
    message = (body.get("message") or "").strip()
    if not message:
        return JSONResponse({"error": "Message is empty."}, status_code=400)
    try:
        from rca.chat_parser import parse_chat_input
        params = parse_chat_input(message, today=date.today().isoformat())
        result = await asyncio.to_thread(
            run_rca,
            params["target_date"],
            params["n_days"],
            params.get("holiday_note", ""),
            params.get("manual_comp_dates") or None,
        )
        run_id = str(uuid.uuid4())[:8]
        if len(_recent_runs) >= _RUNS_MAX:
            _recent_runs.pop(next(iter(_recent_runs)))
        _recent_runs[run_id] = result
        save_run(run_id, result)
        html = templates.env.get_template("report.html").render({**result, "run_id": run_id})
        return JSONResponse({"html": html, "run_id": run_id})
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    except Exception as e:
        logger.exception("Error in /api/chat")
        return JSONResponse({"error": "Analysis failed. Please try again."}, status_code=500)


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    df = load_data()
    date_min = df["Date"].min().strftime("%Y-%m-%d")
    date_max = df["Date"].max().strftime("%Y-%m-%d")
    return templates.TemplateResponse(request, "index.html", {
        "date_min": date_min,
        "date_max": date_max,
    })


@app.post("/analyse", response_class=HTMLResponse)
async def analyse(
    request: Request,
    target_date: str = Form(...),
    n_days: int = Form(...),
    holiday_note: str = Form(""),
    manual_comp_dates: str = Form(""),
    dow_normalize: str = Form(""),
    last_week: str = Form(""),
):
    try:
        manual_dates = [d.strip() for d in manual_comp_dates.split(",") if d.strip()]
        use_dow = dow_normalize in ("1", "true", "on")
        use_last_week = last_week in ("1", "true", "on")
        result = await asyncio.to_thread(
            run_rca, target_date, n_days, holiday_note, manual_dates or None, use_dow, use_last_week
        )
        run_id = str(uuid.uuid4())[:8]
        if len(_recent_runs) >= _RUNS_MAX:
            oldest = next(iter(_recent_runs))
            _recent_runs.pop(oldest)
        _recent_runs[run_id] = result
        save_run(run_id, result)
        ctx = {**result, "run_id": run_id}
        return templates.TemplateResponse(request, "report.html", ctx)
    except ValueError as e:
        try:
            df = load_data()
            return templates.TemplateResponse(request, "index.html", {
                "error": str(e),
                "date_min": df["Date"].min().strftime("%Y-%m-%d"),
                "date_max": df["Date"].max().strftime("%Y-%m-%d"),
            })
        except Exception:
            return templates.TemplateResponse(request, "index.html", {"error": str(e)})
    except Exception as e:
        logger.exception("Unhandled error in /analyse")
        try:
            df = load_data()
            return templates.TemplateResponse(request, "index.html", {
                "error": "An unexpected error occurred. Please try again or contact support.",
                "date_min": df["Date"].min().strftime("%Y-%m-%d"),
                "date_max": df["Date"].max().strftime("%Y-%m-%d"),
            }, status_code=500)
        except Exception:
            return HTMLResponse(
                "<html><body style='font-family:sans-serif;padding:2rem'>"
                "<h2>Unexpected Error</h2>"
                "<p>Please return to the <a href='/'>home page</a>.</p>"
                "</body></html>",
                status_code=500,
            )


# ---------------------------------------------------------------------------
# Export route
# ---------------------------------------------------------------------------

@app.get("/export/{run_id}")
async def export_report(run_id: str):
    result = _recent_runs.get(run_id) or load_runs().get(run_id)
    if not result:
        return HTMLResponse("<p>Report not found or expired. Please run a new analysis.</p>", status_code=404)
    html = templates.env.get_template("report.html").render(result)
    filename = f"rca_{result.get('target_date', run_id)}.html"
    return Response(
        content=html,
        media_type="text/html",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# Prompt API
# ---------------------------------------------------------------------------

@app.get("/api/prompts")
async def get_prompts():
    return JSONResponse(all_prompts())


@app.post("/api/prompts/{name}")
async def update_prompt(name: str, request: Request):
    if name not in AGENT_NAMES:
        return JSONResponse({"error": f"Unknown agent: {name}"}, status_code=404)
    body = await request.json()
    content = body.get("content", "").strip()
    if not content:
        return JSONResponse({"error": "Content cannot be empty."}, status_code=400)
    save_override(name, content)
    return JSONResponse({"status": "saved", "name": name})


@app.post("/api/prompts/{name}/restore")
async def restore_prompt(name: str):
    if name not in AGENT_NAMES:
        return JSONResponse({"error": f"Unknown agent: {name}"}, status_code=404)
    restore_default(name)
    return JSONResponse({
        "status": "restored",
        "name": name,
        "content": get_default_content(name),
    })


@app.get("/api/prompts/{name}/history")
async def prompt_history(name: str):
    if name not in AGENT_NAMES:
        return JSONResponse({"error": f"Unknown agent: {name}"}, status_code=404)
    return JSONResponse({"name": name, "history": get_history(name)})


# ---------------------------------------------------------------------------
# Runs history API
# ---------------------------------------------------------------------------

@app.get("/api/runs")
async def get_runs(limit: int = 100):
    return JSONResponse(list_runs(limit=limit))


@app.delete("/api/runs/{run_id}")
async def delete_run_endpoint(run_id: str):
    _recent_runs.pop(run_id, None)
    deleted = delete_run(run_id)
    if not deleted:
        return JSONResponse({"error": "Run not found."}, status_code=404)
    return JSONResponse({"status": "deleted", "run_id": run_id})


@app.get("/api/runs/{run_id}")
async def get_run(run_id: str):
    result = _recent_runs.get(run_id)
    if not result:
        # Try loading from JSON directly in case it was evicted from memory
        from rca.persistence import load_runs as _load
        all_runs = _load()
        result = all_runs.get(run_id)
    if not result:
        return JSONResponse({"error": "Run not found."}, status_code=404)
    return JSONResponse(result)


# ---------------------------------------------------------------------------
# Cache reload
# ---------------------------------------------------------------------------

@app.post("/reload")
async def reload():
    reload_data()
    reload_all()
    clear_rca_cache()
    return {"status": "Data, prompt, and RCA caches cleared."}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
