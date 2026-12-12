"""Pure metric formulas. Every number the system reports is computed here (or in dbt SQL),
never by the LLM. Convention: None in -> None out (unknown); negative input -> ValueError."""
import math
from typing import Optional, Sequence


def _check(**kw):
    for k, v in kw.items():
        if v is not None and v < 0:
            raise ValueError(f"{k} must be >= 0, got {v}")


def sales_velocity(units: Sequence[Optional[float]]) -> Optional[float]:
    """Average units/day over the given days. Null days are skipped (missing != zero sales).
    Example: [10, 12, None, 14] -> (10+12+14)/3 = 12.0
    """
    vals = [u for u in units if u is not None]
    if not vals:
        return None
    _check(units=min(vals))
    return sum(vals) / len(vals)


def conservative_velocity(v7: Optional[float], v30: Optional[float]) -> Optional[float]:
    """Higher of the 7d/30d velocity. For stockout prevention, assuming faster sales
    (lower cover) is the safe error. Example: v7=12, v30=10 -> 12."""
    _check(velocity_7d=v7, velocity_30d=v30)
    vals = [v for v in (v7, v30) if v is not None]
    return max(vals) if vals else None


def days_of_cover(on_hand: Optional[float], velocity: Optional[float]) -> Optional[float]:
    """Days until stock runs out. Example: 100 units, 10/day -> 10.0.
    Zero velocity with stock -> inf (no sales, never runs out); 0 stock -> 0."""
    if on_hand is None or velocity is None:
        return None
    _check(on_hand=on_hand, velocity=velocity)
    if on_hand == 0:
        return 0.0
    if velocity == 0:
        return math.inf
    return on_hand / velocity


def safety_stock(velocity: Optional[float], safety_days: float) -> Optional[float]:
    """Buffer units. Example: 10/day * 7 days = 70."""
    if velocity is None:
        return None
    _check(velocity=velocity, safety_days=safety_days)
    return velocity * safety_days


def reorder_point(velocity: Optional[float], lead_time_days: Optional[float],
                  safety: Optional[float]) -> Optional[float]:
    """ROP = velocity * lead_time + safety. Example: 10*14 + 70 = 210 -> reorder when on_hand <= 210."""
    if velocity is None or lead_time_days is None or safety is None:
        return None
    _check(velocity=velocity, lead_time_days=lead_time_days, safety=safety)
    return velocity * lead_time_days + safety


def contribution_margin(revenue, cogs, fees, ads, returns) -> Optional[float]:
    """CM = revenue - cogs - fees - ads - returns. Example: 1000-400-150-100-50 = 300."""
    parts = (revenue, cogs, fees, ads, returns)
    if any(p is None for p in parts):
        return None
    _check(**dict(zip(("revenue", "cogs", "fees", "ads", "returns"), parts)))
    return revenue - cogs - fees - ads - returns


def acos(ad_spend: Optional[float], ad_sales: Optional[float]) -> Optional[float]:
    """ACOS % = spend / ad_sales * 100. Example: 20/100 -> 20.0. ad_sales == 0 -> None."""
    if ad_spend is None or ad_sales is None:
        return None
    _check(ad_spend=ad_spend, ad_sales=ad_sales)
    return None if ad_sales == 0 else ad_spend / ad_sales * 100


def tacos(ad_spend: Optional[float], total_sales: Optional[float]) -> Optional[float]:
    """TACOS % = spend / total_sales * 100. Example: 20/400 -> 5.0."""
    if ad_spend is None or total_sales is None:
        return None
    _check(ad_spend=ad_spend, total_sales=total_sales)
    return None if total_sales == 0 else ad_spend / total_sales * 100


def velocity_trend_pct(v7: Optional[float], v30: Optional[float]) -> Optional[float]:
    """Recent-vs-baseline demand trend in percent. v7=12, v30=10 -> +20.0."""
    if v7 is None or v30 is None:
        return None
    _check(velocity_7d=v7, velocity_30d=v30)
    return None if v30 == 0 else (v7 - v30) / v30 * 100


def urgency_score(doc: Optional[float], lead_time_days: float, risk: str) -> int:
    """0-100 triage score for sorting human attention (not a probability).

    Cover far below lead time approaches 100; healthy/overstock stays low.
    """
    if risk == "OVERSTOCK":
        return 5
    if doc is None:
        return 50  # unknown needs a human look
    if doc == math.inf:
        return 5
    ratio = doc / lead_time_days if lead_time_days else 1.0
    if risk == "CRITICAL":
        score = 100 - ratio * 20          # ratio 0 -> 100, ratio 0.5 -> 90
    elif risk == "HIGH":
        score = 90 - (ratio - 0.5) * 40  # ratio 0.5 -> 90, ratio 1 -> 70
    elif risk == "MEDIUM":
        score = 65 - min(ratio - 1, 1) * 25
    else:  # LOW
        score = max(10, 40 - (ratio - 1) * 10)
    return int(round(max(0, min(100, score))))


def gap_revenue_at_risk(doc, lead_time_days, velocity, price) -> Optional[float]:
    """Estimated revenue exposed if stock runs out before a PO could arrive.

    ``max(0, lead - cover) * velocity * price``. An estimate for triage,
    never a promised loss figure.
    """
    if None in (doc, lead_time_days, velocity, price) or doc == math.inf:
        return None
    _check(days_of_cover=doc, lead_time_days=lead_time_days, velocity=velocity, price=price)
    return round(max(0.0, lead_time_days - doc) * velocity * price, 2)
