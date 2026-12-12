"""Supplier-grouped purchase-order drafts.

The agent only *drafts* orders. A named human still approves each proposal in
``approval.POStore`` before anything is treated as decided.
"""
from collections import defaultdict


def build_po_drafts(status: list) -> list:
    """Group flagged products by supplier with quantities and estimated cost."""
    groups = defaultdict(list)
    for item in status:
        if item.get("flagged") and item.get("suggested_qty", 0) > 0:
            groups[item.get("supplier") or "Unknown supplier"].append(item)

    drafts = []
    for supplier in sorted(groups):
        lines = sorted(groups[supplier], key=lambda x: (-x.get("urgency_score", 0), x["asin"]))
        drafts.append({
            "supplier": supplier,
            "line_count": len(lines),
            "total_units": sum(int(x["suggested_qty"]) for x in lines),
            "estimated_cost": round(sum(float(x.get("estimated_po_cost") or 0) for x in lines), 2),
            "earliest_stockout_date": min(
                (x["stockout_date"] for x in lines if x.get("stockout_date")), default=None
            ),
            "lines": [
                {
                    "asin": x["asin"],
                    "sku": x.get("sku"),
                    "title": x.get("title"),
                    "risk": x["risk"],
                    "suggested_qty": int(x["suggested_qty"]),
                    "unit_cogs": x.get("cogs"),
                    "estimated_cost": x.get("estimated_po_cost"),
                    "stockout_date": x.get("stockout_date"),
                }
                for x in lines
            ],
        })
    return drafts
