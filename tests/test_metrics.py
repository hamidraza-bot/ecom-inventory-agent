import math
import pytest
from inventory_agent import metrics as m


def test_velocity_basic_and_null_skipped():
    assert m.sales_velocity([10, 12, 14]) == 12
    assert m.sales_velocity([10, None, 14]) == 12      # null = missing, not zero
    assert m.sales_velocity([0, 0]) == 0

def test_velocity_empty_and_negative():
    assert m.sales_velocity([]) is None
    assert m.sales_velocity([None]) is None
    with pytest.raises(ValueError): m.sales_velocity([5, -1])

def test_conservative_velocity():
    assert m.conservative_velocity(12, 10) == 12
    assert m.conservative_velocity(None, 10) == 10
    assert m.conservative_velocity(None, None) is None

def test_days_of_cover():
    assert m.days_of_cover(100, 10) == 10
    assert m.days_of_cover(100, 0) == math.inf
    assert m.days_of_cover(0, 0) == 0
    assert m.days_of_cover(None, 5) is None
    with pytest.raises(ValueError): m.days_of_cover(-1, 5)

def test_reorder_point():
    ss = m.safety_stock(10, 7)
    assert ss == 70 and m.reorder_point(10, 14, ss) == 210
    assert m.reorder_point(0, 14, 0) == 0
    assert m.reorder_point(None, 14, 0) is None
    with pytest.raises(ValueError): m.reorder_point(-1, 14, 0)

def test_contribution_margin():
    assert m.contribution_margin(1000, 400, 150, 100, 50) == 300
    assert m.contribution_margin(100, 100, 0, 0, 0) == 0
    assert m.contribution_margin(100, 200, 0, 0, 0) == -100   # negative margin is valid
    assert m.contribution_margin(None, 1, 1, 1, 1) is None
    with pytest.raises(ValueError): m.contribution_margin(-5, 1, 1, 1, 1)

def test_acos_tacos():
    assert m.acos(20, 100) == 20
    assert m.acos(20, 0) is None and m.acos(None, 5) is None
    assert m.tacos(20, 400) == 5
    assert m.tacos(0, 400) == 0 and m.tacos(5, 0) is None
    with pytest.raises(ValueError): m.acos(-1, 10)
