# Interview cheatsheet (20 questions)

**60-second pitch:** I built an inventory agent for an Amazon-style seller on synthetic data. SQL (dbt + DuckDB)
and Python compute velocity, days of cover, reorder point and risk. An LLM only explains those precomputed facts;
its output is schema-validated and rejected if it contains a number not in the input. The system only proposes
purchase orders. A named human approves. On 20 injected stockout cases it flagged 20 with 0 false positives
(synthetic data, so this proves the logic works, not that it works on real Amazon data).

1. **Why not let the LLM calculate?** LLMs are unreliable at arithmetic and cannot be unit-tested. Numbers come from tested code.
2. **What is days of cover?** units_on_hand / sales_velocity. Compared against supplier lead time.
3. **Why max(7d, 30d) velocity?** Conservative for stockouts: overestimating sales is the cheaper mistake than a stockout.
4. **Staging vs marts?** Staging = cleaned 1:1 copies of raw. Marts = joined, business-ready tables.
5. **How do you stop hallucinated numbers?** Regex-extract numbers from output, reject any not in input facts, then fall back to a template.
6. **Prompt injection?** Titles are untrusted data. The action field is a closed enum, the model cannot approve anything, and approval needs a named human.
7. **Idempotency?** Alert table with a time window per ASIN, so reruns do not spam.
8. **ACOS vs TACOS?** ACOS = ad spend / ad-attributed sales. TACOS = ad spend / total sales.
9. **How did you test it?** 40 pytest tests, 12 dbt data tests, Streamlit AppTest, and an evaluation against injected ground-truth labels.
10. **Limitations?** Synthetic data, simple constant-velocity model, no real fees/returns, no promotions or stockout-censored demand.
11. **Why DuckDB?** Embedded analytics SQL with zero server setup; dbt models port to BigQuery/Snowflake later.
12. **What is urgency score?** A 0-100 triage ranking from cover vs lead time — for sorting human attention, not a probability.
13. **Gap revenue at risk?** max(0, lead - cover) x velocity x price: revenue exposed if stock runs out before a PO could arrive. An estimate, not a promised loss.
14. **Why dedupe proposals?** Rerunning the agent reuses the open proposal per product instead of creating duplicates; alerts are suppressed for 24h.
15. **How do approvals audit?** SQLite store records who decided, when, and an optional note; illegal state transitions raise.
16. **What if the LLM provider is down?** The call is caught and a deterministic template explanation is used; the pipeline never crashes on the LLM.
17. **Mock vs real LLM?** Mock is deterministic for demo/CI. Anthropic/OpenAI providers sit behind the same validated interface, fake-client tested.
18. **How does n8n fit?** Daily schedule runs the CLI, parses latest_run.json, and sends a Telegram summary only when products are flagged. Humans still approve POs.
19. **Why pinned dependencies?** Unpinned dbt-core broke fresh installs; tested ranges make clone-to-demo reproducible.
20. **What would production need?** Real marketplace ingestion, Postgres + auth for approvals, demand forecasting with seasonality, multi-warehouse stock, and alert reply wiring.
