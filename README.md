# 📦 Inventory Intelligence Agent

**Stockout risk, reorder quantities and supplier PO drafts for e-commerce sellers —
computed by SQL/Python, explained by a validated LLM, approved by a human.**

> Built on synthetic data that simulates Amazon seller operations. No real Amazon
> data, no scraping, and no order is ever placed automatically.

[![CI](https://github.com/hamidraza-bot/ecom-inventory-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/hamidraza-bot/ecom-inventory-agent/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![dbt](https://img.shields.io/badge/dbt-DuckDB-FF694B?logo=dbt&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-dashboard-FF4B4B?logo=streamlit&logoColor=white)
![n8n](https://img.shields.io/badge/n8n-automation-EA4B71?logo=n8n&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

**Design principle:** numbers are computed by SQL/Python. The LLM only explains.
A named human makes the final decision.

## ✨ What it does

- **Risk board** — every product ranked by urgency (0–100) with days of cover,
  supplier lead time, projected stockout date and reorder-by date.
- **Reorder engine** — conservative velocity `max(7d, 30d)`, safety stock,
  reorder point, suggested PO quantity and estimated PO cost per product.
- **Economics** — 30-day revenue, contribution margin, ACOS and TACOS per product,
  plus gap revenue at risk and overstock capital tied up.
- **Supplier PO drafts** — flagged lines grouped by supplier with units, cost and
  earliest stockout, exportable as CSV.
- **Guardrailed LLM explanations** — Mock (default), Anthropic or OpenAI. Output must
  pass a pydantic schema, a closed action enum, risk equality and a foreign-number
  guard, or a deterministic template is used. Provider outages never crash the pipeline.
- **Human-in-the-loop approvals** — proposals are deduplicated across runs, decisions
  need a named human, and everything is audit-logged in SQLite.
- **Idempotent alerts** — console, file or Telegram delivery, suppressed per product
  inside a 24h window. Includes a ready-to-import **n8n daily workflow**.
- **Premium Streamlit dashboard** — KPIs, risk charts, filters/search, product detail
  with sales history, approval centre and CSV downloads. First load auto-bootstraps
  the demo warehouse, so hosted deploys work with zero manual steps.

## 🏗 Architecture

```mermaid
flowchart LR
  A[Synthetic CSVs<br/>30 products · 90 days] --> B[dbt staging<br/>clean + dedupe]
  B --> C[dbt marts<br/>velocity · stock · margin · ACOS/TACOS]
  C --> D[Python engine<br/>cover · ROP · risk · urgency · PO qty/cost]
  D --> E[LLM explains<br/>precomputed facts only]
  E --> F{Validate<br/>schema · enum · no foreign numbers}
  F -- fail --> G[Template fallback]
  F -- ok --> H[Idempotent alert]
  G --> H
  H --> I[Human approves / rejects<br/>audit-logged]
  D --> J[Dashboard + CSV reports<br/>+ supplier PO drafts]
```

## 🚀 Quickstart (one command)

```bash
git clone https://github.com/hamidraza-bot/ecom-inventory-agent.git
cd ecom-inventory-agent
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

make demo     # synthetic data + warehouse + evaluation + agent run + reports
make app      # Streamlit dashboard at http://localhost:8501
make test     # 40 tests
```

No API key needed: the demo runs on a deterministic MockLLM.

### Canonical dbt path

```bash
make data     # regenerate seeded synthetic data (seed 42)
make dbt      # dbt build: 6 models + 12 data tests on DuckDB
make eval     # score flags against ground-truth labels
make run      # propose POs, send alerts, write reports/
make status   # ranked risk table in the terminal
```

### CLI

```bash
python -m inventory_agent demo --dbt          # full demo via dbt
python -m inventory_agent run --notifier file # console | file | telegram
python -m inventory_agent list-pos
python -m inventory_agent approve 3 --by "Your Name" --note "supplier confirmed"
python -m inventory_agent reject 4 --by "Your Name"
```

### Docker

```bash
make docker   # builds and serves the dashboard on :8501
```

### Deploy the dashboard (Streamlit Cloud)

1. Push this repo to GitHub.
2. On [share.streamlit.io](https://share.streamlit.io), create an app from the repo
   with main file `app/streamlit_app.py`.
3. Done — the app auto-bootstraps its synthetic warehouse on first load.
   Optional secrets: `LLM_PROVIDER`, `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`.

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for Docker, n8n and Telegram setup.

## 📊 Measured results (seed 42, synthetic — reproduce with `make eval`)

| Metric | Result |
|---|---|
| Injected stockout cases detected | **20 / 20** |
| False positives (healthy, overstock, dirty-data products) | **0** |
| False negatives | **0** |
| Precision / recall | **1.000 / 1.000** |
| Risk split | 12 CRITICAL · 8 HIGH · 7 LOW · 3 OVERSTOCK |
| pytest | **40 passed** |
| dbt build (6 models + 12 data tests) | **18 / 18 passed** |

**Read this before quoting the table:** the labels and the data come from the same
generator, and stockout cases were generated with a clear margin from the risk
thresholds. 20/20 shows the logic is correct and consistent — not that it would
score 100% on real, noisy marketplace data.

## 🧪 How it is tested

- Formula unit tests (zero / null / negative / boundary) for velocity, cover, ROP,
  margin, ACOS/TACOS, urgency and revenue-at-risk.
- LLM guardrail tests: valid JSON, invalid JSON (retry then fallback), hallucinated
  number, prompt injection via product title, provider outage fallback, and
  Anthropic/OpenAI request handling with fake clients.
- Approval state machine, named-human rule, audit log, proposal dedupe and alert
  idempotency across restarts (persistent SQLite).
- Bootstrap-from-scratch test, CLI tests, n8n workflow structure test.
- dbt tests: `not_null`, `unique`, `accepted_values`, `relationships`, plus two
  custom SQL tests; ground-truth evaluation against injected labels.
- CI on Python 3.11 + 3.12: lint → data → dbt → tests → eval → pipeline smoke run.

## 🧠 Design decisions and trade-offs

- **Velocity = max(7d, 30d).** Conservative: underestimating sales risks a stockout,
  which is the more expensive mistake.
- **Risk is relative to lead time**, not a fixed day count — 10 days of cover is fine
  for a 3-day supplier and fatal for a 30-day one. Thresholds live in `config.py`
  and are env-overridable (`INVENTORY_*`).
- **The LLM never calculates.** It receives precomputed facts; any number not in
  those facts is rejected. Titles are untrusted data; the model has no tools and no
  approval power.
- **Proposals, not orders.** Reruns reuse open proposals instead of spamming new
  ones; alerts are suppressed inside the idempotency window.
- **dbt is canonical, bootstrap is pragmatic.** `make dbt` builds the warehouse with
  models + tests; the dashboard/CLI fallback builds identical marts directly in
  DuckDB so hosted demos work on first load.
- **Pinned dependency ranges.** Unpinned `dbt-core` broke fresh installs; ranges in
  `requirements.txt` are the tested set.

## ⚠️ Limitations and next steps

- Synthetic data only; constant-velocity model (no trend forecasting, promotions or
  stockout-censored demand). Velocity trend is reported, not yet forecast with.
- Fees are an assumed flat 15%; returns are 0 (no data), so contribution margin is
  illustrative. Currency figures reflect the synthetic catalogue scale.
- Live Anthropic/OpenAI/Telegram delivery needs operator credentials and is
  fake-client tested, not exercised in CI. Telegram `/approve` replies are not wired
  back — approvals happen in the dashboard/CLI.
- Approval store is local SQLite (ephemeral on hosted demos); a production version
  would use Postgres + auth.
- Next: real marketplace/API ingestion, demand forecasting with seasonality,
  multi-warehouse stock, and BigQuery/Snowflake dbt targets.

## 📁 Project structure

```
app/streamlit_app.py            Premium dashboard (risk board, product, approvals)
src/inventory_agent/            Engine: metrics, risk, reorder, LLM guardrails,
                                approvals, alerts, bootstrap, CLI, PO drafts
dbt_project/                    Staging + marts models and data tests (DuckDB)
data/generate_synthetic_data.py Seeded generator (30 products, dirty-data cases)
n8n_workflows/                  Daily alert workflow (import-ready JSON)
tests/                          40 pytest tests
docs/                           Deployment guide, results, interview cheatsheet
.github/workflows/              CI (3.11/3.12) + daily report
Dockerfile                      One-command dashboard container
```

## 👤 Author

**Hamid Raza** — AI Automation Engineer building AI agents, chatbots, RAG systems
and n8n workflows.

- GitHub: [hamidraza-bot](https://github.com/hamidraza-bot)
- LinkedIn: [hamid-raza-b4338938a](https://www.linkedin.com/in/hamid-raza-b4338938a)
- Fiverr: [hamidraza462](https://www.fiverr.com/hamidraza462)

## 📄 License

MIT — see [LICENSE](LICENSE).
