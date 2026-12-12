import math
from inventory_agent.reorder import suggested_order_qty
from inventory_agent.risk import classify_risk, is_flagged


def test_qty_worked_example():
    assert suggested_order_qty(10, 14, 50, 0) == 390   # 10*(14+30) - 50

def test_qty_never_negative_and_zero_velocity():
    assert suggested_order_qty(10, 14, 10_000, 0) == 0
    assert suggested_order_qty(0, 14, 5, 0) == 0
    assert suggested_order_qty(None, 14, 5, 0) == 0

def test_inbound_reduces_qty():
    assert suggested_order_qty(10, 14, 50, 100) == 290

def test_risk_levels():
    assert classify_risk(3, 14) == "CRITICAL"
    assert classify_risk(10, 14) == "HIGH"
    assert classify_risk(20, 14) == "MEDIUM"
    assert classify_risk(40, 14) == "LOW"
    assert classify_risk(150, 14) == "OVERSTOCK"

def test_risk_edges():
    assert classify_risk(0, 14) == "CRITICAL"           # already out of stock
    assert classify_risk(math.inf, 14) == "OVERSTOCK"   # stock but no sales
    assert classify_risk(None, 14) == "MEDIUM"          # unknown -> human look
    assert classify_risk(14, 14) == "MEDIUM"            # boundary: not yet HIGH
    assert is_flagged("HIGH") and not is_flagged("MEDIUM")
