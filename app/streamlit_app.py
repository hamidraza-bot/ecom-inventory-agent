"""Inventory Intelligence Agent dashboard.

Run locally:  make app
Deploy:       Streamlit Cloud -> main file ``app/streamlit_app.py``

First load auto-bootstraps the synthetic demo warehouse, so a fresh clone or
hosted deploy works without manual data/dbt steps. Numbers are computed by
SQL/Python; the LLM only explains; a named human approves every PO.
"""
import math
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from inventory_agent.approval import POStore  # noqa: E402
from inventory_agent.bootstrap import ensure_demo_ready  # noqa: E402
from inventory_agent.config import Config  # noqa: E402
from inventory_agent.llm_client import Explainer, make_llm  # noqa: E402
from inventory_agent.pipeline import (  # noqa: E402
    compute_status, default_store_path, load_mart, load_performance, run, write_reports,
)
from inventory_agent.purchase_orders import build_po_drafts  # noqa: E402
from inventory_agent.alerts import FileNotifier  # noqa: E402

RISK_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "OVERSTOCK": 4}
RISK_COLORS = {"CRITICAL": "#ef4444", "HIGH": "#f97316", "MEDIUM": "#eab308",
               "LOW": "#22c55e", "OVERSTOCK": "#38bdf8"}

st.set_page_config(page_title="Inventory Intelligence Agent", page_icon="📦", layout="wide")
st.markdown("""
<style>
  .block-container {padding-top: 2rem; max-width: 1400px;}
  div[data-testid="stMetric"] {background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.09);
    border-radius: 14px; padding: 14px 16px;}
  .hero {background: linear-gradient(120deg, rgba(34,197,94,.16), rgba(56,189,248,.10));
    border: 1px solid rgba(255,255,255,.10); border-radius: 18px; padding: 22px 26px; margin-bottom: 14px;}
  .hero h1 {margin: 0 0 6px 0; font-size: 2.1rem;}
  .hero p {margin: 0; opacity: .85;}
</style>
""", unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def load_status():
    ensure_demo_ready()
    return compute_status(load_mart(), Config.from_env())


@st.cache_data(show_spinner=False)
def load_history(asin):
    ensure_demo_ready()
    return load_performance(asin=asin)


def get_store():
    try:
        return POStore(str(default_store_path()))
    except Exception:
        return POStore("/tmp/ecom-inventory-agent/inventory_agent.db")


def money(value):
    return "-" if value is None or (isinstance(value, float) and math.isnan(value)) else f"${value:,.0f}"


with st.spinner("Preparing inventory warehouse…"):
    status = load_status()
df = pd.DataFrame(status)
df["days_of_cover"] = df["days_of_cover"].replace(float("inf"), None)
df = df.sort_values(["urgency_score", "asin"], ascending=[False, True]).reset_index(drop=True)
flagged = df[df["flagged"]]

st.markdown("""
<div class="hero">
  <h1>📦 Inventory Intelligence Agent</h1>
  <p>Stockout risk, reorder quantities and supplier PO drafts for an e-commerce seller —
  computed by SQL/Python, explained by a validated LLM, approved by a human.</p>
</div>
""", unsafe_allow_html=True)
st.warning("Synthetic demo data simulating Amazon seller operations. Not real Amazon data, "
           "no scraping, and no order is ever placed automatically.")

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Products tracked", len(df))
k2.metric("Need attention", len(flagged),
          f"{int((df.risk == 'CRITICAL').sum())} critical · {int((df.risk == 'HIGH').sum())} high")
k3.metric("Gap revenue at risk", money(flagged["gap_revenue_at_risk"].sum()),
          help="Estimated revenue exposed if flagged stock runs out before a PO could arrive.")
k4.metric("Draft PO investment", money(flagged["estimated_po_cost"].sum()),
          f"{int(flagged['suggested_qty'].sum()):,} units")
k5.metric("Overstock capital", money(df.loc[df.risk == "OVERSTOCK", "inventory_value_at_cost"].sum()),
          f"{int((df.risk == 'OVERSTOCK').sum())} products")

tab_risk, tab_product, tab_po, tab_method = st.tabs(
    ["🚨 Risk board", "🔎 Product detail", "✅ Approval centre", "🧭 How it works"])

with tab_risk:
    f1, f2, f3 = st.columns([2, 2, 3])
    risks = f1.multiselect("Risk", list(RISK_ORDER), default=list(RISK_ORDER))
    suppliers = f2.multiselect("Supplier", sorted(df["supplier"].dropna().unique()),
                               default=sorted(df["supplier"].dropna().unique()))
    search = f3.text_input("Search title / ASIN / SKU", placeholder="e.g. earbuds or B00006")
    view = df[df["risk"].isin(risks) & df["supplier"].isin(suppliers)]
    if search:
        needle = search.strip().lower()
        view = view[view.apply(lambda r: needle in str(r["title"]).lower()
                               or needle in str(r["asin"]).lower()
                               or needle in str(r["sku"]).lower(), axis=1)]

    c1, c2 = st.columns([1, 2])
    counts = df["risk"].value_counts().reindex(list(RISK_ORDER)).fillna(0).reset_index()
    counts.columns = ["risk", "products"]
    fig = px.pie(counts, names="risk", values="products", hole=0.55, color="risk",
                 color_discrete_map=RISK_COLORS, title="Products by risk")
    fig.update_layout(margin=dict(t=50, b=10, l=10, r=10), legend_title_text="")
    c1.plotly_chart(fig, width="stretch")

    chart = view.head(15).copy()
    chart["label"] = chart["asin"] + " · " + chart["risk"]
    fig2 = px.bar(chart, x="days_of_cover", y="label", color="risk", orientation="h",
                  color_discrete_map=RISK_COLORS,
                  title="Days of cover — highest urgency first",
                  labels={"days_of_cover": "Days of cover", "label": ""})
    fig2.update_layout(margin=dict(t=50, b=10, l=10, r=10), yaxis=dict(autorange="reversed"),
                       legend_title_text="")
    c2.plotly_chart(fig2, width="stretch")

    cols = ["priority_rank", "asin", "title", "supplier", "risk", "urgency_score",
            "days_of_cover", "lead_time_days", "stockout_date", "units_on_hand",
            "velocity", "reorder_point", "suggested_qty", "estimated_po_cost",
            "gap_revenue_at_risk", "acos_30d", "tacos_30d"]
    st.dataframe(view[cols], width="stretch", hide_index=True, column_config={
        "priority_rank": st.column_config.NumberColumn("Rank", width="small"),
        "days_of_cover": st.column_config.NumberColumn("Cover (days)", format="%.1f"),
        "velocity": st.column_config.NumberColumn("Velocity/day", format="%.1f"),
        "reorder_point": st.column_config.NumberColumn("Reorder point", format="%.0f"),
        "suggested_qty": st.column_config.NumberColumn("Suggested qty", format="%d"),
        "estimated_po_cost": st.column_config.NumberColumn("Est. PO cost", format="$%.0f"),
        "gap_revenue_at_risk": st.column_config.NumberColumn("Revenue at risk", format="$%.0f"),
        "acos_30d": st.column_config.NumberColumn("ACOS 30d %", format="%.1f"),
        "tacos_30d": st.column_config.NumberColumn("TACOS 30d %", format="%.1f"),
    })
    st.download_button("⬇ Download risk board CSV", view.to_csv(index=False),
                       "inventory_status.csv", "text/csv")

with tab_product:
    pick = st.selectbox("Product", df["asin"],
                        format_func=lambda a: f"{a} — {df.loc[df.asin == a, 'title'].iloc[0]}")
    row = df[df.asin == pick].iloc[0]
    m1, m2, m3, m4 = st.columns(4)
    cover = row["days_of_cover"]
    m1.metric("Risk", row["risk"], f"urgency {int(row['urgency_score'])}/100")
    m2.metric("Days of cover", "-" if pd.isna(cover) else f"{cover:.1f}",
              f"lead time {int(row['lead_time_days'])} days")
    m3.metric("On hand / velocity", f"{int(row['units_on_hand']):,}",
              f"{row['velocity']:.1f} units/day" if pd.notna(row["velocity"]) else "unknown velocity")
    m4.metric("Suggested PO", f"{int(row['suggested_qty']):,} units", money(row["estimated_po_cost"]))
    st.caption(f"Supplier: {row['supplier']} · SKU {row['sku']} · Price {money(row['price'])} · "
               f"COGS {money(row['cogs'])} · Margin/unit {money(row['margin_per_unit'])} · "
               f"Projected stockout: {row['stockout_date'] or '-'} · "
               f"Reorder by: {row['reorder_by_date'] or '-'} · "
               f"30d revenue {money(row['revenue_30d'])} · ACOS {row['acos_30d']:.1f}% · "
               f"TACOS {row['tacos_30d']:.1f}%")

    history = pd.DataFrame(load_history(pick))
    if not history.empty:
        history["sale_date"] = pd.to_datetime(history["sale_date"])
        fig = px.line(history, x="sale_date", y="units_sold", title="Daily units sold (synthetic)",
                      labels={"sale_date": "", "units_sold": "Units/day"})
        fig.update_layout(margin=dict(t=50, b=10, l=10, r=10))
        st.plotly_chart(fig, width="stretch")

    if st.button("🤖 Explain this product (validated LLM)"):
        facts = dict(asin=pick, title_untrusted=row["title"], risk=row["risk"],
                     lead_time_days=int(row["lead_time_days"]),
                     days_of_cover=None if pd.isna(cover) else round(float(cover), 1),
                     reorder_point=round(float(row["reorder_point"]))
                     if pd.notna(row["reorder_point"]) else 0,
                     suggested_qty=int(row["suggested_qty"]))
        explanation = Explainer(make_llm()).explain([facts])[pick]
        st.info(f"{explanation.explanation}\n\nSuggested action: "
                f"**{explanation.suggested_action}** — a named human makes the final decision.")

with tab_po:
    st.subheader("Supplier PO drafts")
    drafts = build_po_drafts(status)
    if drafts:
        st.dataframe(pd.DataFrame([{
            "Supplier": d["supplier"], "Lines": d["line_count"], "Units": d["total_units"],
            "Estimated cost": d["estimated_cost"],
            "Earliest stockout": d["earliest_stockout_date"],
        } for d in drafts]), width="stretch", hide_index=True,
            column_config={"Estimated cost": st.column_config.NumberColumn(format="$%.0f")})
    else:
        st.success("No flagged products — no PO drafts needed.")

    st.subheader("Human approval")
    st.caption("The agent proposes; only a named human approves or rejects. "
               "Decisions are audit-logged in SQLite (ephemeral on hosted demos).")
    if st.button("▶ Run agent pass (propose POs + write reports)"):
        store = get_store()
        result = run(store=store, notifier=FileNotifier("reports/alerts.txt"),
                     cfg=Config.from_env(), status=status)
        try:
            write_reports(result)
        except Exception:
            pass
        st.success(f"Flagged {result['report']['flagged']} · proposals created "
                   f"{result['report']['proposals_created']} · reused "
                   f"{result['report']['proposals_reused']} · alerts sent "
                   f"{result['report']['alerts_sent']} (24h idempotency).")
        st.rerun()

    store = get_store()
    pos = store.list_pos()
    if pos:
        st.dataframe(pd.DataFrame(pos)[["id", "asin", "qty", "risk", "status", "supplier",
                                        "estimated_cost", "decided_by", "created_at"]],
                     width="stretch", hide_index=True)
        proposed = [p for p in pos if p["status"] == "proposed"]
        if proposed:
            po_id = st.selectbox("Proposed PO", [p["id"] for p in proposed],
                                 format_func=lambda i: f"#{i} — "
                                 f"{next(p['asin'] for p in proposed if p['id'] == i)}")
            decider = st.text_input("Your name (required — named human decision)")
            note = st.text_input("Decision note (optional)")
            a1, a2 = st.columns(2)
            if a1.button("✅ Approve", type="primary"):
                try:
                    store.approve(po_id, decider, note)
                    st.success(f"PO #{po_id} approved by {decider}.")
                    st.rerun()
                except ValueError as ex:
                    st.error(str(ex))
            if a2.button("❌ Reject"):
                try:
                    store.reject(po_id, decider, note)
                    st.success(f"PO #{po_id} rejected by {decider}.")
                    st.rerun()
                except ValueError as ex:
                    st.error(str(ex))
    else:
        st.info("No proposals yet — run the agent pass above.")

with tab_method:
    st.markdown("""
### How it works
1. **dbt + DuckDB** clean the raw feeds (dedupe, drop null/negative sales) and build
   staging views + marts: velocity, latest stock, margin, ACOS/TACOS.
2. **Python** computes days of cover, safety stock, reorder point, lead-time-relative
   risk, urgency, stockout date, suggested PO quantity and cost. Every formula is unit-tested.
3. **The LLM only explains** precomputed facts. Output must pass a pydantic schema, a
   closed action enum, risk equality, and a foreign-number guard — otherwise a
   deterministic template is used. Product titles are treated as untrusted data.
4. **A named human approves** every PO proposal. Alerts are idempotent per product (24h).

### Honest limits
- Synthetic data only (seed 42): 20 injected stockouts detected 20/20 with 0 false
  positives proves the logic is consistent, not real-world accuracy.
- Constant-velocity model; assumed 15% referral fee; returns = 0 (no data).
- Live LLM/Telegram delivery needs operator credentials and is not exercised in CI.
""")
