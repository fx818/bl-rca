# BuyLeads RCA Tool

An internal web-based Root Cause Analysis tool for the IndiaMart BuyLeads platform. Given a target date, it automatically analyses drops in BL Transactions, DAU, and Approvals using a multi-agent AI pipeline, then produces a ranked root cause report.

---

## What It Does

You pick a date where something looks off. The tool pulls data from `data.xlsx`, compares it against a chosen comparison window, runs four specialist AI agents in parallel, and outputs a structured report with:

- Ranked root causes (with impact and evidence)
- Executive summary
- Section-wise analysis: Approval, DAU, Traffic & Transactions, Holiday Context
- Day-by-day breakdowns per metric
- AI narrative per section

---

## Running Locally

### 1. Prerequisites

- Python 3.11+
- `data.xlsx` in the project root (Sheet2 must be populated)
- An OpenAI-compatible LLM endpoint (OpenAI, Azure, local via Ollama, etc.)

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment

Copy `.env.example` to `.env` and fill in your LLM credentials:

```bash
cp .env.example .env
```

```env
LLM_BASE_URL=https://api.openai.com/v1   # or your custom endpoint
LLM_API_KEY=sk-...
LLM_MODEL=gpt-4o                          # or any compatible model name
```

### 4. Start the server

```bash
python main.py
```

Or with uvicorn directly:

```bash
uvicorn main:app --reload --port 8000
```

Open `http://localhost:8000` in your browser.

---

## Using the Tool

### Homepage — Run an RCA

1. **Target Date** — the date you want to investigate
2. **Comparison Window** — choose one of two modes:
   - **Last N Days** — compare against the average of the last 1–15 consecutive days before the target
   - **Custom Dates** — pick up to 15 specific dates (non-consecutive, random) to compare against
3. **Context Note** *(optional)* — free-text note about known events (Diwali, server incident, IPL, etc.)
4. Click **Run Analysis** — takes 30–90 seconds depending on the LLM

### Report Page

The report is structured into sections:

| Section | What it covers |
|---|---|
| **Executive Summary** | Ranked root causes, overall narrative, key metrics to watch |
| **Approval Analysis** | Ad generation, approvals, approval rate across Msite / Android / Desktop / iOS |
| **DAU Analysis** | Daily Active Users broken down by platform, channel, seller tier, city tier, state, and sold tier |
| **Traffic & Transactions** | BL Txn by channel and seller tier, paid mobile visitors, desktop traffic |
| **Holiday Context** | Indian public holiday detection (±3 days), user-provided context note |

Each metric row shows:
- Target date value
- Comparison period average
- % change (colour-coded: red = drop, green = rise)
- Expandable day-by-day breakdown

The sticky section nav at the top lets you jump between sections. Print button generates a print-friendly version.

### Prompts Page — `/prompts`

All five AI agent prompts can be viewed and edited from the UI:

- **Approval Agent** — analyses the approval funnel
- **DAU Agent** — analyses Daily Active Users
- **Traffic Agent** — analyses transactions and traffic
- **Holiday Agent** — assesses holiday/event impact
- **Synthesizer** — merges all findings into ranked root causes

Each prompt file lives in `prompts/<agent_name>.md`. Edits made in the UI are saved to `prompts/overrides.json` and take effect immediately. The original `.md` files are never modified — you can restore defaults at any time per agent.

---

## How the AI Pipeline Works

The tool uses **LangGraph** to run a parallel multi-agent graph:

```
START
  └─ prepare          (loads data, serialises into graph state)
       ├─ approval_agent   ─┐
       ├─ dau_agent         ├─ run in parallel
       ├─ traffic_agent     │
       └─ holiday_agent    ─┘
            └─ synthesize   (merges all 4 outputs → ranked causes + summary)
END
```

Each agent:
1. Receives the target row and comparison DataFrame
2. Runs rule-based metric analysis (no LLM — pure pandas math)
3. Formats the numbers into a structured text block
4. Calls the LLM with its own system prompt + a rendered `.md` user prompt
5. Returns an AI narrative

The synthesizer receives all four narratives plus the top metric drops, and produces the final structured output (root causes, executive summary, key metrics).

---

## Project Structure

```
bl-rca/
├── main.py                  # FastAPI app, routes, Jinja2 filters
├── data.xlsx                # Source data (Sheet2 only)
├── requirements.txt
├── .env                     # LLM credentials (not committed)
├── .env.example
│
├── rca/
│   ├── data_loader.py       # Loads Sheet2, get_rows() with range or custom date modes
│   ├── analysers.py         # Rule-based metric computation (approval, DAU, traffic)
│   ├── holiday_checker.py   # Indian public holiday detection (2025–2026)
│   ├── llm_client.py        # LLM calls, per-agent system prompts, output parser
│   ├── prompt_loader.py     # Loads/overrides .md prompts, thread-safe persistence
│   ├── engine.py            # Orchestrates the LangGraph run, returns template dict
│   └── agents/
│       ├── state.py         # LangGraph TypedDict state
│       ├── nodes.py         # Node functions (prepare, 4 agents, synthesize)
│       └── graph.py         # Graph wiring (fan-out / fan-in topology)
│
├── prompts/
│   ├── approval_agent.md
│   ├── dau_agent.md
│   ├── traffic_agent.md
│   ├── holiday_agent.md
│   ├── synthesizer.md
│   └── overrides.json       # Saved prompt overrides (auto-created)
│
└── templates/
    ├── index.html           # Homepage — RCA form
    ├── report.html          # Report output page
    └── prompts.html         # Prompt editor page
```

---

## Data Format

The tool reads **Sheet2** from `data.xlsx`. Expected columns include:

- `Date` — date column (parsed automatically)
- `DAY` — day of week label
- Approval columns: `Overall - Generation`, `Overall - Approval`, `Overall - Approval %`, platform-specific approval columns
- DAU columns: `BL_DAU`, `Desktop_DAU`, `Android_DAU`, `iOS_DAU`, notification/channel DAUs, tier DAUs, state DAUs
- Transaction columns: `BL_Txn`, platform-specific txn columns, paid visitor columns, desktop traffic columns

Column names are normalised on load (extra whitespace stripped). Missing columns are skipped gracefully — the tool only analyses columns that exist in the data.

---

## Configuration Reference

| Variable | Description |
|---|---|
| `LLM_BASE_URL` | Base URL of an OpenAI-compatible API |
| `LLM_API_KEY` | API key |
| `LLM_MODEL` | Model name (e.g. `gpt-4o`, `gpt-4-turbo`, local model name) |

The tool uses `temperature=0.3` and per-section `max_tokens` limits (400–900) to keep responses concise and deterministic.

---

## Reload Cache

If you update `data.xlsx` or edit prompt files directly on disk, hit the reload endpoint to clear caches:

```bash
curl -X POST http://localhost:8000/reload
```

---

## Holiday Coverage

Indian public holidays are hardcoded for 2025–2026 in `rca/holiday_checker.py`. The holiday agent also detects holidays within ±3 days of the target date. To extend coverage beyond 2026, add entries to the `INDIAN_HOLIDAYS` dict in that file.
