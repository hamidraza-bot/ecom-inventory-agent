# Changelog

## 1.0.0 — 2026-12-12

First public release, enhanced from the original build:

- **Fixed fresh installs**: pinned dependency ranges (unpinned `dbt-core` broke
  `pip install`); dbt schema tests updated for dbt 1.11.
- **One-command demo**: `make demo` / `python -m inventory_agent demo` generates
  data, builds the warehouse, evaluates and runs the agent. Dashboard and CLI
  auto-bootstrap a missing warehouse (identical marts to the dbt build).
- **Enriched engine**: urgency score + priority rank, stockout/reorder-by dates,
  velocity trend, estimated PO cost, margin per unit, gap revenue at risk,
  overstock capital, 30-day revenue/margin/ACOS/TACOS per product.
- **Supplier PO drafts** grouped with units, cost and earliest stockout;
  CSV/JSON report exports (`latest_run.json`, `inventory_status.csv`,
  `purchase_order_drafts.csv`).
- **Persistent human-in-the-loop**: SQLite proposal/alert store, proposal dedupe
  across runs, named-human decisions with audit log (who/when/note), CLI
  `list-pos` / `approve` / `reject` / `log` / `status`.
- **Premium Streamlit dashboard**: KPI cards, risk donut + cover chart,
  filters/search, product detail with sales history, approval centre,
  methodology tab, dark theme. Verified with Streamlit AppTest.
- **LLM providers**: Mock (default), Anthropic and OpenAI with env-configurable
  models, fake-client tests, and provider-outage template fallback.
- **Alerts**: console/file/Telegram notifiers with 24h per-product idempotency.
- **n8n workflow completed**: schedule → run → parse report → flagged? →
  Telegram summary / no-op, with setup sticky note.
- **Packaging & CI**: `pyproject.toml` + console script, Dockerfile with
  healthcheck, Streamlit Cloud config, Dependabot, CI matrix Python 3.11/3.12
  (lint → data → dbt → tests → eval → smoke), daily report workflow.
- **Tests**: 28 → 40 pytest tests; dbt build 18/18; evaluation 20/20 detected,
  0 false positives (synthetic seed 42).
