"""All business thresholds live here (documented, one place to change).

Every value can be overridden with an ``INVENTORY_*`` environment variable so
the same code can run a demo, a client pilot, or CI without edits.
"""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    safety_days: float = 7.0          # safety stock = velocity * safety_days
    target_cover_days: float = 30.0   # PO sized to cover lead time + this many days
    critical_ratio: float = 0.5       # CRITICAL if days_of_cover < lead_time * ratio
    medium_buffer_days: float = 14.0  # MEDIUM if cover < lead_time + buffer
    overstock_days: float = 90.0      # OVERSTOCK if cover > this
    alert_window_hours: int = 24      # idempotency window
    fee_rate: float = 0.15            # assumed referral fee (synthetic assumption)

    def __post_init__(self):
        for name in ("safety_days", "target_cover_days", "medium_buffer_days", "overstock_days"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be >= 0")
        if not 0 < self.critical_ratio <= 1:
            raise ValueError("critical_ratio must be in (0, 1]")
        if not 0 <= self.fee_rate < 1:
            raise ValueError("fee_rate must be in [0, 1)")
        if self.alert_window_hours < 0:
            raise ValueError("alert_window_hours must be >= 0")

    @classmethod
    def from_env(cls, environ=None) -> "Config":
        env = os.environ if environ is None else environ
        defaults = cls()

        def _float(key, fallback):
            raw = env.get(key)
            return fallback if raw in (None, "") else float(raw)

        return cls(
            safety_days=_float("INVENTORY_SAFETY_DAYS", defaults.safety_days),
            target_cover_days=_float("INVENTORY_TARGET_COVER_DAYS", defaults.target_cover_days),
            critical_ratio=_float("INVENTORY_CRITICAL_RATIO", defaults.critical_ratio),
            medium_buffer_days=_float("INVENTORY_MEDIUM_BUFFER_DAYS", defaults.medium_buffer_days),
            overstock_days=_float("INVENTORY_OVERSTOCK_DAYS", defaults.overstock_days),
            alert_window_hours=int(_float("INVENTORY_ALERT_WINDOW_HOURS", defaults.alert_window_hours)),
            fee_rate=_float("INVENTORY_FEE_RATE", defaults.fee_rate),
        )


DEFAULT = Config()
