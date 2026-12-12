import math
from typing import Optional

from .config import DEFAULT, Config


def suggested_order_qty(velocity: Optional[float], lead_time_days: float, on_hand: float,
                        inbound: float, cfg: Config = DEFAULT) -> int:
    """Units to order so stock covers lead time + target_cover_days.
    Example: v=10, lead=14, cover=30, on_hand=50, inbound=0 -> 10*44 - 50 = 390.
    Never negative. Unknown/zero velocity -> 0 (human must decide)."""
    if lead_time_days is None or lead_time_days <= 0:
        raise ValueError("lead_time_days must be > 0")
    if on_hand is None or on_hand < 0 or inbound is None or inbound < 0:
        raise ValueError("on_hand and inbound must be >= 0")
    if velocity is not None and velocity < 0:
        raise ValueError("velocity must be >= 0")
    if velocity is None or velocity == 0:
        return 0
    need = velocity * (lead_time_days + cfg.target_cover_days) - on_hand - inbound
    return max(0, math.ceil(need))
