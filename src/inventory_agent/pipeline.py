"""Pipeline: mart -> Python numbers -> risk -> validated explanation -> PROPOSED POs -> alerts.

Design rule: SQL/Python compute every number. The LLM only explains facts.
A named human approves every purchase order. Nothing here places an order.
"""
import csv
import json
import math
import os
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import duckdb

from . import metrics as m
from .alerts import AlertManager, ConsoleNotifier
from .approval import POStore
from .config import DEFAULT, Config
from .llm_client import Explainer, make_llm
from .purchase_orders import build_po_drafts
from .reorder import suggested_order_qty
from .risk import classify_risk, is_flagged

ROOT = Path(__file__).resolve().parents[2]


def default_db_path() -> Path:
    return Path(os.getenv("INVENTORY_WAREHOUSE_PATH") or ROOT / "warehouse.duckdb")


def default_store_path() -> Path:
    return Path(os.getenv("INVENTORY_STORE_PATH") or ROOT / "reports" / "inventory_agent.db")


def _none(x):
    if x is None:
        return None
    try:
        if x != x:  # NaN
            return None
    except Exception:
        pass
    return float(x)


def _as_date(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _round(value, digits=2):
    return None if value is None or value == math.inf else round(float(value), digits)


def compute_status(rows: list, cfg: Config = DEFAULT) -> list:
    """Enrich mart rows with every computed decision field (pure Python)."""
    out = []
    for r in rows:
        v7, v30 = _none(r.get("velocity_7d")), _none(r.get("velocity_30d"))
        v = m.conservative_velocity(v7, v30)
        on_hand = r.get("units_on_hand")
        inbound = r.get("units_inbound") or 0
        lead = r.get("lead_time_days")
        doc = m.days_of_cover(on_hand, v)
        safety = m.safety_stock(v, cfg.safety_days)
        rop = m.reorder_point(v, lead, safety)
        risk = classify_risk(doc, lead, cfg)
        qty = suggested_order_qty(v, lead, on_hand, inbound, cfg)
        price, cogs = _none(r.get("price")), _none(r.get("cogs"))
        as_of = _as_date(r.get("as_of"))
        stockout_date = None
        if as_of and doc is not None and doc != math.inf:
            stockout_date = (as_of + timedelta(days=math.ceil(doc))).isoformat()
        reorder_by = None
        if as_of and v and rop is not None and on_hand is not None:
            days_until_rop = (on_hand - rop) / v
            reorder_by = (as_of + timedelta(days=math.floor(days_until_rop))).isoformat()
        out.append(dict(
            asin=r["asin"], sku=r.get("sku"), title=r.get("title"),
            supplier=r.get("supplier"), as_of=as_of.isoformat() if as_of else None,
            lead_time_days=lead, units_on_hand=on_hand, units_inbound=inbound,
            price=price, cogs=cogs,
            velocity_7d=_round(v7), velocity_30d=_round(v30),
            velocity=_round(v), velocity_trend_pct=_round(m.velocity_trend_pct(v7, v30), 1),
            days_of_cover=doc, safety_stock=_round(safety, 1), reorder_point=_round(rop, 1),
            risk=risk, flagged=is_flagged(risk),
            urgency_score=m.urgency_score(doc, lead, risk),
            suggested_qty=qty,
            estimated_po_cost=_round(qty * cogs) if cogs is not None else None,
            inventory_value_at_cost=_round(on_hand * cogs) if cogs is not None and on_hand is not None else None,
            margin_per_unit=_round(price * (1 - cfg.fee_rate) - cogs)
            if price is not None and cogs is not None else None,
            gap_revenue_at_risk=m.gap_revenue_at_risk(doc, lead, v, price),
            stockout_date=stockout_date, reorder_by_date=reorder_by,
            revenue_30d=_round(_none(r.get("revenue_30d"))),
            units_sold_30d=_round(_none(r.get("units_sold_30d")), 0),
            ad_spend_30d=_round(_none(r.get("ad_spend_30d"))),
            contribution_margin_30d=_round(_none(r.get("contribution_margin_30d"))),
            acos_30d=_round(_none(r.get("acos_30d")), 1),
            tacos_30d=_round(_none(r.get("tacos_30d")), 1),
        ))
    ranked = sorted(out, key=lambda x: (-x["urgency_score"], x["asin"]))
    for rank, item in enumerate(ranked, start=1):
        item["priority_rank"] = rank
    return out


def _query(db_path, sql, params=None) -> list:
    path = Path(db_path) if db_path else default_db_path()
    if not path.exists():
        raise FileNotFoundError(
            f"warehouse not found at {path}. Run `make demo` (or `make data && make dbt`) first.")
    con = duckdb.connect(str(path), read_only=True)
    try:
        df = con.execute(sql, params or []).df()
    finally:
        con.close()
    return df.astype(object).where(df.notna(), None).to_dict("records")


def load_mart(db_path=None) -> list:
    return _query(db_path, "select * from mart_inventory_status order by asin")


def load_performance(db_path=None, asin: str = None) -> list:
    sql = "select * from mart_daily_product_performance"
    params = []
    if asin:
        sql += " where asin = ?"
        params.append(asin)
    sql += " order by sale_date, asin"
    return _query(db_path, sql, params)


def _facts(flagged: list) -> list:
    facts = []
    for s in flagged:
        doc = s["days_of_cover"]
        facts.append(dict(
            asin=s["asin"], title_untrusted=s.get("title") or "",
            days_of_cover=None if doc is None or doc == math.inf else round(doc, 1),
            reorder_point=round(s["reorder_point"]) if s["reorder_point"] is not None else 0,
            risk=s["risk"], lead_time_days=s["lead_time_days"],
            suggested_qty=s["suggested_qty"]))
    return facts


def run(db_path=None, llm=None, store=None, notifier=None, cfg: Config = DEFAULT,
        now=None, status=None) -> dict:
    """Run one agent pass. Proposes POs (deduped) and sends idempotent alerts."""
    status = compute_status(load_mart(db_path), cfg) if status is None else status
    store = store or POStore()
    notifier = notifier or ConsoleNotifier()
    explainer = Explainer(llm or make_llm())
    flagged = sorted((s for s in status if s["flagged"]),
                     key=lambda x: (-x["urgency_score"], x["asin"]))
    expl = explainer.explain(_facts(flagged))
    am = AlertManager(store, notifier, cfg.alert_window_hours)
    sent = created = reused = 0
    proposals = []
    for s in flagged:
        existing = store.find_open_proposal(s["asin"]) if hasattr(store, "find_open_proposal") else None
        if existing:
            po_id, reused = existing["id"], reused + 1
        else:
            po_id = store.propose(s["asin"], s["suggested_qty"], s["risk"],
                                  supplier=s.get("supplier") or "",
                                  estimated_cost=s.get("estimated_po_cost"))
            created += 1
        proposals.append({"po_id": po_id, "asin": s["asin"], "qty": s["suggested_qty"],
                          "risk": s["risk"], "supplier": s.get("supplier"),
                          "estimated_cost": s.get("estimated_po_cost")})
        e = expl[s["asin"]]
        lines = [f"[{s['risk']}] {s['asin']} — {s.get('title') or 'Untitled product'}",
                 e.explanation,
                 f"Suggested PO qty: {s['suggested_qty']:,}"
                 + (f" (est. cost ${s['estimated_po_cost']:,.2f})"
                    if s.get("estimated_po_cost") is not None else "")]
        if s.get("stockout_date"):
            lines.append(f"Projected stockout: {s['stockout_date']} "
                         f"(supplier lead time {s['lead_time_days']} days)")
        lines.append(f"Human decision required: /approve {po_id} or /reject {po_id}")
        sent += am.maybe_send(s["asin"], "\n".join(lines), now)

    risk_counts = Counter(s["risk"] for s in status)
    report = dict(
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        as_of=max((s["as_of"] for s in status if s.get("as_of")), default=None),
        products=len(status), flagged=len(flagged), alerts_sent=sent,
        risk_counts=dict(sorted(risk_counts.items())),
        proposals_created=created, proposals_reused=reused, proposals=proposals,
        total_suggested_units=sum(s["suggested_qty"] for s in flagged),
        estimated_po_cost=round(sum(s["estimated_po_cost"] or 0 for s in flagged), 2),
        gap_revenue_at_risk=round(sum(s["gap_revenue_at_risk"] or 0 for s in flagged), 2),
        overstock_capital_at_cost=round(sum(
            s["inventory_value_at_cost"] or 0 for s in status if s["risk"] == "OVERSTOCK"), 2),
        supplier_po_drafts=build_po_drafts(status),
        llm_stats=explainer.stats, llm_failures=explainer.failures,
        data_note="Synthetic demo data unless a real warehouse is connected.",
    )
    return dict(status=status, report=report, store=store, explanations=expl)


def _jsonable(value):
    if isinstance(value, float) and (math.isinf(value) or math.isnan(value)):
        return None
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def write_reports(result: dict, out_dir=None) -> dict:
    """Write latest_run.json + inventory_status.csv + purchase_order_drafts.csv."""
    out = Path(out_dir) if out_dir else ROOT / "reports"
    out.mkdir(parents=True, exist_ok=True)
    paths = {}
    report_path = out / "latest_run.json"
    report_path.write_text(json.dumps(_jsonable(result["report"]), indent=1), encoding="utf-8")
    paths["report"] = str(report_path)

    status_path = out / "inventory_status.csv"
    rows = [_jsonable(s) for s in result["status"]]
    if rows:
        with status_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
    paths["status_csv"] = str(status_path)

    po_path = out / "purchase_order_drafts.csv"
    with po_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["supplier", "asin", "sku", "title", "risk", "suggested_qty",
                         "unit_cogs", "estimated_cost", "stockout_date"])
        for draft in result["report"].get("supplier_po_drafts", []):
            for line in draft["lines"]:
                writer.writerow([draft["supplier"], line["asin"], line["sku"], line["title"],
                                 line["risk"], line["suggested_qty"], line["unit_cogs"],
                                 line["estimated_cost"], line["stockout_date"]])
    paths["po_drafts_csv"] = str(po_path)
    return paths


if __name__ == "__main__":
    from .cli import main
    raise SystemExit(main(["run"]))
