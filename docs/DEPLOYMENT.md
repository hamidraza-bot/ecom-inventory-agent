# Deployment guide

The demo needs **no API keys**: MockLLM explanations + console/file alerts work
out of the box on seeded synthetic data.

## 1. Local

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
make demo        # data + warehouse + eval + agent run + reports/
make app         # http://localhost:8501
```

Canonical warehouse build with dbt models + data tests:

```bash
make data && make dbt && make test && make eval && make run
```

## 2. Streamlit Cloud (free hosted dashboard)

1. Push the repo to GitHub.
2. Go to [share.streamlit.io](https://share.streamlit.io) → **New app**.
3. Repository: `hamidraza-bot/ecom-inventory-agent`, branch `main`,
   main file: `app/streamlit_app.py`.
4. Deploy. First load auto-bootstraps the synthetic warehouse (DuckDB SQL
   fallback building the same marts as dbt), so no manual steps are needed.

Optional secrets (App settings → Secrets):

```toml
LLM_PROVIDER = "openai"        # or "anthropic"
OPENAI_API_KEY = "..."         # only if provider is openai
ANTHROPIC_API_KEY = "..."      # only if provider is anthropic
```

Notes: the approval store is local SQLite and resets when the hosted app
restarts. That is fine for a demo; use Postgres + auth for production.

## 3. Docker

```bash
docker build -t ecom-inventory-agent .
docker run --rm -p 8501:8501 ecom-inventory-agent
# or: make docker
```

The image pre-runs the demo so the dashboard opens with data ready.

## 4. n8n daily automation (self-hosted)

Import `n8n_workflows/inventory_alert_workflow.json`, then:

1. **Run pipeline** node: replace `/path/to/ecom-inventory-agent` with the real
   repo path on the n8n host (repo + venv must exist there; the Execute Command
   node needs a self-hosted n8n).
2. **Send Telegram summary** node: attach your Telegram credential and set the
   chat ID.
3. Activate. Schedule: daily 08:00 (n8n instance timezone). The workflow runs
   the agent, parses `reports/latest_run.json`, and only messages when at
   least one product is flagged. PO proposals still need human approval in
   the dashboard/CLI — n8n never orders anything.

## 5. Telegram alerts (direct)

```bash
export ALERT_NOTIFIER=telegram
export TELEGRAM_BOT_TOKEN=...   # from @BotFather
export TELEGRAM_CHAT_ID=...
python -m inventory_agent run
```

## 6. Real LLM explanations

```bash
pip install ".[openai]"       # or ".[anthropic]"
export LLM_PROVIDER=openai    # or anthropic
export OPENAI_API_KEY=...
python -m inventory_agent run
```

Every LLM reply is schema-validated and rejected if it contains a number that
was not in the computed facts; failures fall back to a deterministic template.

## 7. Configuration

All thresholds are env-overridable — see `.env.example`
(`INVENTORY_SAFETY_DAYS`, `INVENTORY_TARGET_COVER_DAYS`,
`INVENTORY_ALERT_WINDOW_HOURS`, `INVENTORY_FEE_RATE`, path overrides).
