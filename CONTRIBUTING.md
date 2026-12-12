# Contributing

Thanks for your interest. This is a portfolio/demo project on synthetic data.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
make demo
```

## Before opening a PR

```bash
make lint
make data && make dbt
make test
make eval
```

All four must pass. CI runs the same steps on Python 3.11 and 3.12.

## Ground rules

- **Numbers are computed by SQL/Python, never by the LLM.** New metrics need a
  pure function in `metrics.py` (or a dbt model) plus unit tests.
- **No automatic ordering.** Anything that decides a purchase order must go
  through the named-human approval flow.
- **Honest results.** Synthetic-data metrics must be labelled as such; never
  present design targets or demo numbers as real-world performance.
- **No secrets in the repo.** Keys come from environment variables only
  (see `.env.example`).
