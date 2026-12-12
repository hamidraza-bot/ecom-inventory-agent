from typing import Literal

from pydantic import BaseModel, Field

Risk = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "OVERSTOCK"]
# Closed set: the LLM can never emit an action like "APPROVE_ALL".
Action = Literal["REVIEW_PO", "MONITOR", "NO_ACTION", "REVIEW_OVERSTOCK"]


class Explanation(BaseModel):
    asin: str
    risk_level: Risk
    explanation: str = Field(min_length=5, max_length=400)
    suggested_action: Action
    confidence: float = Field(ge=0, le=1)
