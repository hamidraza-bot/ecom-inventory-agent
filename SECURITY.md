# Security

- No real marketplace data is used; the demo runs entirely on seeded synthetic
  data. No scraping.
- API keys and bot tokens are read from environment variables only and must
  never be committed (`.env` and `.streamlit/secrets.toml` are git-ignored).
- Product titles are treated as untrusted input: they are sanitised before
  reaching an LLM, the model's action field is a closed enum, and any number
  not present in the computed facts causes the explanation to be rejected.
- The agent only *proposes* purchase orders. Approval requires a named human
  and is audit-logged; there is no code path that places an order.
- To report a vulnerability, open a GitHub issue (without secrets) or contact
  the maintainer via LinkedIn.
