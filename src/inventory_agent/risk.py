import math
from typing import Optional

from .config import DEFAULT, Config

ORDER = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]


def classify_risk(doc: Optional[float], lead_time_days: float, cfg: Config = DEFAULT) -> str:
    """Risk from days-of-cover vs supplier lead time.
    CRITICAL: doc < lead*critical_ratio (stock out well before a PO could arrive)
    HIGH:     doc < lead               (stock out before a PO could arrive)
    MEDIUM:   doc < lead + buffer
    OVERSTOCK: doc > overstock_days
    LOW:      otherwise. Unknown cover -> MEDIUM (needs a human look)."""
    if lead_time_days is None or lead_time_days <= 0:
        raise ValueError("lead_time_days must be > 0")
    if doc is not None and doc < 0:
        raise ValueError("days_of_cover must be >= 0")
    if doc is None:
        return "MEDIUM"
    if doc == math.inf or doc > cfg.overstock_days:
        return "OVERSTOCK"
    if doc < lead_time_days * cfg.critical_ratio:
        return "CRITICAL"
    if doc < lead_time_days:
        return "HIGH"
    if doc < lead_time_days + cfg.medium_buffer_days:
        return "MEDIUM"
    return "LOW"


def is_flagged(risk: str) -> bool:
    """Agent flags HIGH and CRITICAL for human attention."""
    return risk in ("HIGH", "CRITICAL")
